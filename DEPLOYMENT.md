# Deploying Constrix: Oracle Cloud + Cloudflare Pages

```text
Browser ──> Cloudflare Pages          https://app.example.com  (or <project>.pages.dev)
Browser / phone ──> https://api.example.com ──> Caddy ──┐   Oracle Cloud VM (Ampere A1, arm64)
                                                        ├─ backend  FastAPI, runs migrations on start
                                                        ├─ worker   IFC, indexing, agents
                                                        └─ db       Postgres 15 + pgvector (not exposed)
```

- **Backend, worker and database** run with Docker Compose on one Oracle "Always Free"
  VM (VM.Standard.A1.Flex, 2 OCPU, 12 GB RAM, Ubuntu). Every image is multi-arch, so the
  same files work unchanged on an amd64 VPS (Contabo, Hetzner, ...).
- **Caddy** is the only thing listening on the internet (80/443). It gets and renews the
  HTTPS certificate by itself. Postgres has no published port at all; the backend listens
  on `127.0.0.1:8000` for health checks only.
- **Frontend** is a static Vite build on Cloudflare Pages. It reads the API address from
  `VITE_API_BASE_URL` at build time.
- **Data** (database, uploads) lives in named Docker volumes, which survive redeploys.
  A cron job dumps the database and uploads every night at 03:30 and keeps the last 7.

| File | Purpose |
|---|---|
| `docker-compose.prod.yml` | Production services, Postgres tuning, healthchecks, volumes |
| `deploy/Caddyfile` | HTTPS reverse proxy for the API |
| `deploy/production.env.example` | Template for all settings and secrets. The real `deploy/production.env` is git-ignored |
| `deploy/setup-server.sh` | One-time server preparation (Docker, firewall, swap, backup cron) |
| `deploy/init-env.sh` | Creates `deploy/production.env` with a fresh DB password and `SECRET_KEY` |
| `deploy/deploy.sh` | Pull, back up, build, start, wait for health |
| `deploy/compose.sh` | `docker compose` with the production file, env and profile |
| `deploy/backup.sh` | Database + uploads backup (restore commands are at the top of the file) |
| `frontend/public/_headers` | Cache and security headers for Cloudflare Pages |

You will need: an SSH key on your computer, a Cloudflare account, your domain added to
Cloudflare (optional, see step 5), and the OpenAI / Firebase / Gmail credentials you already
use locally.

If you have no SSH key yet, in PowerShell (press Enter at every question):

```powershell
ssh-keygen -t ed25519
```

```powershell
Get-Content $HOME\.ssh\id_ed25519.pub
```

---

## 1. Create the Oracle VM

In the Oracle Cloud console (cloud.oracle.com):

1. **Pick your home region carefully when signing up.** It cannot be changed later, and
   Always Free Ampere capacity exists only there.
2. Open the menu ☰ → **Compute → Instances → Create instance**.
3. **Name:** `constrix`.
4. **Image and shape → Edit:**
   - **Change shape → Ampere → VM.Standard.A1.Flex**, then set **OCPUs = 2** and
     **Memory = 12 GB**. The label "Always Free-eligible" must be shown.
   - **Change image → Canonical Ubuntu 24.04** (it picks the aarch64 build for Ampere
     automatically).
5. **Networking:** let it **create a new virtual cloud network** and a **public subnet**,
   and make sure **Automatically assign public IPv4 address** is on.
6. **Add SSH keys → Paste public keys:** paste the line from `id_ed25519.pub`.
7. **Boot volume:** the default (about 47 GB) works. You can go up to 200 GB in total for free;
   100 GB gives room for uploads and backups.
8. **Create.** When the state is *Running*, copy the **Public IP address**.

> **"Out of capacity for shape VM.Standard.A1.Flex"** is common. Try another
> *Availability domain* in the same form, or retry later. Upgrading the account to
> *Pay As You Go* (Billing → Upgrade) usually fixes it. Always Free resources stay free
> after the upgrade, and you only pay if you create something beyond the free limits.
>
> Oracle may reclaim Always Free instances that sit idle (very low CPU, network and memory
> use over 7 days). A Pay As You Go account is not subject to that.

## 2. Open ports 80 and 443 in the OCI Security List

The VM has two firewalls. This step opens the Oracle side. `setup-server.sh` opens the
one inside the VM.

1. On the instance page, click the **subnet** link (under *Primary VNIC*).
2. **Security → Security Lists → Default Security List for ...**
   (on older consoles: *Security Lists* in the left menu).
3. **Add Ingress Rules**, three rules, each with **Source CIDR `0.0.0.0/0`**:

   | IP Protocol | Destination Port Range | Why |
   |---|---|---|
   | TCP | `80` | Let's Encrypt validation, redirect to HTTPS |
   | TCP | `443` | HTTPS |
   | UDP | `443` | HTTP/3 (optional) |

   Leave the existing SSH rule (TCP 22) as it is. Do **not** add 5432 or 8000.

## 3. Prepare the server (once)

From PowerShell on your computer, in the project folder (replace `SERVER_IP`):

```powershell
scp deploy/setup-server.sh ubuntu@SERVER_IP:~/
```

```powershell
ssh ubuntu@SERVER_IP "sudo bash ~/setup-server.sh"
```

The script:
- updates Ubuntu and turns on automatic security updates and fail2ban;
- **opens 80/443 in the VM's iptables rules.** Oracle's Ubuntu image rejects everything
  except SSH. The script adds the rules above the REJECT line, both live and in
  `/etc/iptables/rules.v4`, so they survive reboots. On a normal VPS it uses `ufw` instead;
- installs Docker Engine and the Compose plugin from Docker's repository (arm64 or amd64);
- adds a 4 GB swap file (`SWAP_SIZE=8G sudo -E bash ...` for a different size);
- creates a `deploy` user that can run Docker and copies your SSH key to it;
- installs the daily backup cron job (`/etc/cron.d/constrix-backup`).

## 4. Get the code and create the settings file

```powershell
ssh deploy@SERVER_IP
```

The repository is private, so give the server a read-only deploy key. On the server:

```bash
ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519
cat ~/.ssh/id_ed25519.pub
```

On GitHub: the repository → **Settings → Deploy keys → Add deploy key**, paste it, and
leave *Allow write access* unchecked. Then on the server:

```bash
git clone git@github.com:anwarrali/smart_construction_platform.git ~/constrix
cd ~/constrix
bash deploy/init-env.sh api.example.com https://app.example.com
```

- First argument: the hostname the API will use. With no domain, run
  `bash deploy/init-env.sh` with no arguments and it uses a free
  `<ip-with-dashes>.sslip.io` name based on the server's public IP.
- Second argument: the frontend's public address (your custom domain, or the
  `https://<project>.pages.dev` address. Pick the Pages project name now (step 7); the
  address is `https://<name>.pages.dev`).

This creates `deploy/production.env` (readable only by you) with a random
`POSTGRES_PASSWORD` and `SECRET_KEY`. Open it and fill in every remaining `CHANGE_ME`:

```bash
nano deploy/production.env
```

- `CORS_ORIGINS`: every address the frontend is served from, comma-separated, no trailing
  `/`, for example `https://constrix.pages.dev,https://app.example.com`.
  To also allow Cloudflare preview builds, set
  `CORS_ORIGIN_REGEX=^https://([a-z0-9-]+\.)?constrix\.pages\.dev$`.
- `FRONTEND_URL`: the address used in emails and push links (your custom domain if you have one).
- `OPENAI_API_KEY`, `FCM_PROJECT_ID`.
- Email through Gmail: turn on 2-Step Verification, create an **App password** under
  Google Account → Security, then `SMTP_HOST=smtp.gmail.com`, `SMTP_USERNAME` and
  `SMTP_FROM_EMAIL` = the Gmail address, `SMTP_PASSWORD` = the 16 characters without spaces.
- `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD`, `BOOTSTRAP_ADMIN_FULL_NAME`: only for
  the first start (see step 8).

Copy the Firebase service account from your computer (PowerShell):

```powershell
scp backend/secrets/fcm-service-account.json deploy@SERVER_IP:~/constrix/backend/secrets/
```

## 5. Point DNS at the server (custom domain)

Skip this step if you use sslip.io.

In Cloudflare: your domain → **DNS → Records → Add record**:

| Type | Name | Content | Proxy status |
|---|---|---|---|
| A | `api` | `SERVER_IP` | **DNS only** (grey cloud) |

Keep the API record **DNS only**. Caddy then gets the certificate directly, and uploads
are not cut off at Cloudflare's 100 MB request limit. Wait until it resolves before deploying:

```powershell
Resolve-DnsName api.example.com
```

## 6. First deploy

On the server:

```bash
cd ~/constrix
bash deploy/deploy.sh --no-pull
```

The first build takes several minutes on the A1 VM. The backend runs the Alembic
migrations on start, including `CREATE EXTENSION IF NOT EXISTS vector` and the HNSW index
on `document_chunks.embedding`. When it prints "API is healthy", check from your computer
(the certificate can take up to a minute the first time). If it times out, port 80/443 is
still closed in the Security List (step 2) or in the VM (`sudo iptables -L INPUT -n`):

```powershell
curl.exe https://api.example.com/health
```

## 7. Frontend on Cloudflare Pages

In Cloudflare: **Workers & Pages → Create → Pages → Connect to Git**, pick the repository:

- **Project name:** e.g. `constrix` → `https://constrix.pages.dev`
- **Production branch:** `main` (or the branch you deploy)
- **Framework preset:** None
- **Root directory:** `frontend`
- **Build command:** `npm run build`
- **Build output directory:** `dist`
- **Environment variables** (Production, and Preview if you use previews):
  - `VITE_API_BASE_URL` = `https://api.example.com/api/v1`
  - `VITE_FIREBASE_API_KEY`, `VITE_FIREBASE_AUTH_DOMAIN`, `VITE_FIREBASE_PROJECT_ID`,
    `VITE_FIREBASE_MESSAGING_SENDER_ID`, `VITE_FIREBASE_APP_ID`, `VITE_FIREBASE_VAPID_KEY`:
    the same values as in your local `frontend/.env`

Node's version comes from `frontend/.nvmrc` and `legacy-peer-deps` from `frontend/.npmrc`.
If `VITE_API_BASE_URL` is missing, the build fails on purpose with a message saying so.
The site has no `404.html`, so Pages serves `index.html` for every route (SPA routing works).

**Custom domain for the frontend:** the Pages project → **Custom domains → Set up a custom
domain** → `app.example.com` (or the bare domain). Cloudflare creates the DNS record and
certificate. Make sure this address is in `CORS_ORIGINS` (step 4). If you changed it, run
`bash deploy/deploy.sh --no-pull` again.

`VITE_*` values are baked in at build time. After changing one, open **Deployments** and
**Retry deployment** on the latest one.

## 8. First login

1. Open the frontend and sign in with the `BOOTSTRAP_ADMIN` account.
2. Change its password.
3. On the server, empty the `BOOTSTRAP_ADMIN_*` values in `deploy/production.env` and run
   `bash deploy/deploy.sh --no-pull`.

---

## Updating

- **Frontend:** every push to the production branch is built and published by Pages.
- **Backend:** after pushing, on the server: `cd ~/constrix && bash deploy/deploy.sh`
  (it takes a backup first).
- **Mobile app:** `mobile_app\tool\build-release.ps1 -ApiBaseUrl https://api.example.com/api/v1`,
  then upload the `.aab` to Google Play.

## Useful commands on the server

```bash
alias dc='bash ~/constrix/deploy/compose.sh'
dc ps                              # service status and health
dc logs -f backend                 # backend logs (also worker, caddy, db)
dc exec db psql -U constrix        # SQL shell
dc exec db psql -U constrix -c "SHOW shared_buffers"
ls -lh /var/backups/constrix       # backups
tail /var/backups/constrix/backup.log
free -h                            # memory and swap
```

## Backups and restore

`deploy/backup.sh` runs at 03:30 server time (UTC on Oracle images) and before every deploy.
It writes `db-<stamp>.sql.gz`, `uploads-<stamp>.tar.gz` and
`private_uploads-<stamp>.tar.gz` to `/var/backups/constrix` and keeps the newest 7 of each
(`BACKUP_KEEP=14` to keep more). The restore commands are at the top of the script.

The backups live on the same VM. They protect against mistakes, not against losing the VM.
Copy one to your computer now and then:

```powershell
scp "deploy@SERVER_IP:/var/backups/constrix/db-*.sql.gz" .
```

## Postgres tuning

Set in `docker-compose.prod.yml` for 12 GB shared with the app: `shared_buffers=2GB`,
`effective_cache_size=6GB`, `work_mem=16MB`, `maintenance_work_mem=1GB` (fast HNSW
builds), `autovacuum_work_mem=256MB`, SSD-friendly `random_page_cost=1.1`. On a server with
different memory, override them in `deploy/production.env` (`PG_SHARED_BUFFERS`,
`PG_EFFECTIVE_CACHE_SIZE`, `PG_WORK_MEM`, `PG_MAINTENANCE_WORK_MEM`). A rule of thumb:
shared_buffers ≈ 15–25% of RAM, effective_cache_size ≈ 50%.

## Moving to another server (Contabo or any Ubuntu VPS)

Nothing in the stack is Oracle-specific except the iptables handling, which
`setup-server.sh` detects automatically.

1. Create the new server (Ubuntu 22.04/24.04, any architecture) with your SSH key.
   On providers that log you in as root: `scp deploy/setup-server.sh root@NEW_IP:~/` and
   `ssh root@NEW_IP "bash ~/setup-server.sh"`. The provider's firewall, if it has one, must
   allow 80/443.
2. Clone the repository as `deploy` (step 4), but **copy** the old `deploy/production.env` and
   `backend/secrets/` instead of running `init-env.sh`, so the database password and
   `SECRET_KEY` stay the same (existing logins and tokens keep working).
3. `bash deploy/deploy.sh --no-pull`, then restore the latest database and uploads backups
   from the old server (commands at the top of `deploy/backup.sh`) and run
   `bash deploy/compose.sh restart backend worker`.
4. Change the `api` A record to the new IP. With a custom domain nothing else changes.
   With sslip.io the API address changes, so update `API_HOST`/`BACKEND_URL`, the Pages
   `VITE_API_BASE_URL`, and rebuild the mobile app.

## Limits

- Maximum upload: 95 MB (`IFC_MAX_FILE_MB`, `INGESTION_MAX_FILE_MB`).
- One IFC file is processed at a time (`IFC_MAX_CONCURRENT_PROCESSING=1`). With 12 GB,
  `IFC_PARSE_MEMORY_MB` can be raised to 2048 for large models.
- Without a domain, the API address is tied to the server's IP. On Oracle the public IP
  stays with the instance until it is terminated; to keep it even then, convert it to a
  *Reserved public IP* (instance → Attached VNICs → IPv4 addresses → Edit).
