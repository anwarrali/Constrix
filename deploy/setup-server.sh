#!/usr/bin/env bash
# One-time preparation of a fresh Ubuntu server (22.04 or 24.04, arm64 or amd64).
#
#   sudo bash deploy/setup-server.sh
#
# Works on an Oracle Cloud VM and on an ordinary VPS (Contabo, Hetzner, ...).
# Environment overrides:
#   SWAP_SIZE=4G          size of /swapfile (0 to skip)
#   FIREWALL=auto         auto | iptables | ufw | none
#   DEPLOY_USER=deploy    the user that owns the checkout and runs Docker
set -euo pipefail

if [[ $EUID -ne 0 ]]; then
  echo "Run this as root: sudo bash deploy/setup-server.sh" >&2
  exit 1
fi

SWAP_SIZE=${SWAP_SIZE:-4G}
FIREWALL=${FIREWALL:-auto}
DEPLOY_USER=${DEPLOY_USER:-deploy}
login_user=${SUDO_USER:-root}

echo "==> Architecture: $(dpkg --print-architecture) ($(uname -m))"

echo "==> System update"
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get upgrade -y
apt-get install -y ca-certificates curl git cron unattended-upgrades fail2ban
dpkg-reconfigure -f noninteractive unattended-upgrades

echo "==> Firewall (SSH, HTTP, HTTPS)"
# Oracle's Ubuntu images ship iptables rules that REJECT everything except SSH,
# saved in /etc/iptables/rules.v4. Opening ports only in the OCI Security List
# is not enough; they must be opened here too. ufw on top of those rules is
# not recommended by Oracle, so on Oracle we edit the iptables rules instead.
if [[ $FIREWALL == auto ]]; then
  if [[ -f /etc/iptables/rules.v4 ]] && grep -q -- '-A INPUT -j REJECT' /etc/iptables/rules.v4; then
    FIREWALL=iptables
  else
    FIREWALL=ufw
  fi
fi

open_iptables_ports() {
  local rules_file=$1 bin=$2
  [[ -f $rules_file ]] || return 0
  for rule in "-p tcp -m state --state NEW -m tcp --dport 80 -j ACCEPT" \
              "-p tcp -m state --state NEW -m tcp --dport 443 -j ACCEPT" \
              "-p udp -m udp --dport 443 -j ACCEPT"; do
    # Live rules: insert just above the first REJECT in INPUT.
    # shellcheck disable=SC2086
    if ! $bin -C INPUT $rule 2>/dev/null; then
      local pos
      pos=$($bin -L INPUT --line-numbers -n | awk '$2 == "REJECT" { print $1; exit }')
      # shellcheck disable=SC2086
      if [[ -n $pos ]]; then $bin -I INPUT "$pos" $rule; else $bin -A INPUT $rule; fi
    fi
    # Saved rules: edit the file rather than running netfilter-persistent save,
    # which would also save Docker's own chains and break them on reboot.
    if ! grep -qF -- "-A INPUT $rule" "$rules_file"; then
      sed -i "0,/^-A INPUT -j REJECT/s//-A INPUT $rule\n&/" "$rules_file"
    fi
  done
}

case $FIREWALL in
  iptables)
    echo "    Oracle-style iptables rules found; opening 80/443 in them."
    open_iptables_ports /etc/iptables/rules.v4 iptables
    if grep -q -- '-A INPUT -j REJECT' /etc/iptables/rules.v6 2>/dev/null; then
      open_iptables_ports /etc/iptables/rules.v6 ip6tables
    fi
    ;;
  ufw)
    apt-get install -y ufw
    ufw default deny incoming
    ufw default allow outgoing
    ufw allow OpenSSH
    ufw allow 80/tcp
    ufw allow 443/tcp
    ufw allow 443/udp
    ufw --force enable
    ;;
  none)
    echo "    Skipping the firewall (FIREWALL=none)."
    ;;
  *)
    echo "FIREWALL must be auto, iptables, ufw or none." >&2
    exit 1
    ;;
esac

echo "==> Docker"
if ! command -v docker >/dev/null 2>&1; then
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
  # shellcheck disable=SC1091
  . /etc/os-release
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${VERSION_CODENAME} stable" \
    > /etc/apt/sources.list.d/docker.list
  apt-get update -y
  apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
systemctl enable --now docker

echo "==> Swap"
if [[ $SWAP_SIZE != 0 ]] && ! swapon --show | grep -q /swapfile; then
  fallocate -l "$SWAP_SIZE" /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi
sysctl -w vm.swappiness=10 >/dev/null
echo 'vm.swappiness=10' > /etc/sysctl.d/99-swappiness.conf

echo "==> ${DEPLOY_USER} user"
if ! id "$DEPLOY_USER" >/dev/null 2>&1; then
  adduser --disabled-password --gecos "" "$DEPLOY_USER"
fi
usermod -aG docker "$DEPLOY_USER"
deploy_home=$(getent passwd "$DEPLOY_USER" | cut -d: -f6)
login_home=$(getent passwd "$login_user" | cut -d: -f6)
install -d -m 700 -o "$DEPLOY_USER" -g "$DEPLOY_USER" "$deploy_home/.ssh"
# Oracle puts your key in /home/ubuntu/.ssh; most VPSes put it in /root/.ssh.
for keys in "$login_home/.ssh/authorized_keys" /root/.ssh/authorized_keys; do
  if [[ -s $keys ]]; then
    install -m 600 -o "$DEPLOY_USER" -g "$DEPLOY_USER" "$keys" "$deploy_home/.ssh/authorized_keys"
    break
  fi
done
install -d -o "$DEPLOY_USER" -g "$DEPLOY_USER" /var/backups/constrix

echo "==> Daily backup at 03:30 (server time)"
cat > /etc/cron.d/constrix-backup <<CRON
30 3 * * * ${DEPLOY_USER} cd ${deploy_home}/constrix && bash deploy/backup.sh >> /var/backups/constrix/backup.log 2>&1
CRON
chmod 644 /etc/cron.d/constrix-backup

echo
echo "Done (firewall: ${FIREWALL}). Next, as the ${DEPLOY_USER} user (ssh ${DEPLOY_USER}@<server-ip>):"
echo "  git clone <your repository URL> ~/constrix"
echo "  cd ~/constrix && bash deploy/init-env.sh api.example.com"
echo "  then follow DEPLOYMENT.md from step 4."
