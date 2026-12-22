# Deploying Constrix: Contabo VPS + Cloudflare

```text
Browser ──> Cloudflare Pages               https://constrix.app   (also constrix.pages.dev)
Browser / phone ──> https://api.constrix.app ──> Caddy ──┐   Contabo Cloud VPS (Ubuntu 24.04, amd64)
                                                         ├─ backend  FastAPI, runs migrations on start
                                                         ├─ worker   IFC, indexing, agents, notifications
                                                         └─ db       Postgres 15 + pgvector (not exposed)
```

- **Backend, worker and database** run with Docker Compose on one Contabo Cloud VPS
  (the cheapest plan: 4 vCPU, 8 GB RAM, EU / Germany). The settings are already sized for
  that machine.
- **Nothing to start by hand.** The backend waits for the database, runs the Alembic
  migrations (including `CREATE EXTENSION vector` for pgvector), then starts. The worker
  starts after the backend is healthy. Every service has `restart: unless-stopped`, so after
  a crash or a reboot Docker starts them again by itself.
- **Caddy** is the only thing listening on the internet (80/443). It gets and renews the
  HTTPS certificate for `api.constrix.app` by itself. Postgres has no published port at all.
  The backend listens on `127.0.0.1:8000` for health checks only.
- **Frontend** is a static Vite build on Cloudflare Pages at `https://constrix.app`. It reads
  the API address from `VITE_API_BASE_URL` at build time.
- **Data** (database, uploads) lives in named Docker volumes, which survive redeploys.
  A cron job dumps the database and uploads every night at 03:30 and keeps the last 7.

| File | Purpose |
|---|---|
| `docker-compose.prod.yml` | Production services, Postgres tuning (8 GB), healthchecks, volumes |
| `deploy/Caddyfile` | HTTPS reverse proxy for the API |
| `deploy/production.env.example` | Template for all settings, pre-filled for constrix.app. The real `deploy/production.env` is git-ignored |
| `deploy/setup-server.sh` | One-time server preparation (firewall, Docker, swap, `deploy` user, backup cron) |
| `deploy/init-env.sh` | Creates `deploy/production.env` with a fresh DB password and `SECRET_KEY` |
| `deploy/deploy.sh` | Pull, back up, build, start, wait for health |
| `deploy/compose.sh` | `docker compose` with the production file, env and profile |
| `deploy/backup.sh` | Database + uploads backup (restore commands are at the top of the file) |
| `frontend/public/_headers` | Cache and security headers for Cloudflare Pages |

You will need: the domain `constrix.app` on Cloudflare, a GitHub account with access to the
repository, and the OpenAI / Firebase / Gmail credentials you already use locally.

**Secrets never go into git.** `.env`, `backend/.env`, `deploy/production.env` and
`backend/secrets/` are in `.gitignore`. They are created or copied on the server only.

---

## 1. Order the Contabo VPS

On contabo.com → **Cloud VPS**:

1. Pick the **cheapest Cloud VPS** plan (4 vCPU, 8 GB RAM, NVMe/SSD storage).
2. **Region:** European Union (Germany).
3. **Image:** Ubuntu **24.04**.
4. **Login:** set a strong **root password** and save it in your password manager. If the
   order form offers an **SSH key** field, paste your public key there (see step 2 for how to
   get it). Then you can skip step 2b.
5. Order. Contabo emails you the **IP address** when the server is ready. This can take from
   a few minutes to a few hours.

Contabo has no cloud firewall in front of the server (unlike Oracle's Security List). The
firewall inside the server (`ufw`, step 3) is the only one, and the setup script turns it on.

## 2. Connect as root from Windows PowerShell

### 2a. Create an SSH key (once per computer)

If `$HOME\.ssh\id_ed25519.pub` does not exist yet, create it (press Enter at every question):

```powershell
ssh-keygen -t ed25519
```

### 2b. Put your key on the server

Replace `SERVER_IP` with the IP from Contabo's email. This asks for the root password one
last time:

```powershell
Get-Content $HOME\.ssh\id_ed25519.pub | ssh root@SERVER_IP "mkdir -p ~/.ssh && chmod 700 ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"
```

The first time, SSH asks whether to trust the server's fingerprint: type `yes`.

Check that the key works. This must log you in **without** asking for a password:

```powershell
ssh root@SERVER_IP
```

Type `exit` to leave.

## 3. Prepare the server (once)

From PowerShell, in the project folder:

```powershell
scp deploy/setup-server.sh root@SERVER_IP:~/
```

```powershell
ssh root@SERVER_IP "bash ~/setup-server.sh"
```

The script takes a few minutes. It:
- updates Ubuntu, and turns on automatic security updates and fail2ban (blocks SSH
  password guessing);
- turns on the **ufw firewall**, allowing only **22** (SSH), **80** and **443** (HTTPS);
- installs Docker Engine and the Compose plugin from Docker's repository (amd64);
- adds a **4 GB swap file** (`SWAP_SIZE=8G bash ~/setup-server.sh` for a different size);
- creates the **`deploy` user**, which can run Docker, and copies your SSH key to it;
- installs the daily backup cron job (`/etc/cron.d/constrix-backup`).

At the end it prints `Next, log in as deploy`. If it prints a **WARNING** about a missing SSH
key, step 2b did not work: do it again, then run the script again (it is safe to repeat).

Check that you can log in as `deploy`:

```powershell
ssh deploy@SERVER_IP
```

**Recommended: turn off password logins.** Only do this once `ssh deploy@SERVER_IP` and
`ssh root@SERVER_IP` both work with your key. Keep one SSH window open while you do it:

```powershell
ssh root@SERVER_IP "echo 'PasswordAuthentication no' > /etc/ssh/sshd_config.d/00-constrix.conf && systemctl reload ssh"
```

If you ever lose your key, Contabo's control panel has a VNC console where the root password
still works.

## 4. Get the code and create the settings file

Everything from here on runs as the `deploy` user:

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
git clone git@github.com:anwarrali/Constrix.git ~/constrix
cd ~/constrix
bash deploy/init-env.sh
```

With no arguments it uses `api.constrix.app` for the API, `https://constrix.app` for the
frontend and `https://constrix.pages.dev` as the Pages address. If your Pages project ends
up with another name (step 7), pass it as the third argument, e.g.
`bash deploy/init-env.sh api.constrix.app https://constrix.app https://constrix-abc.pages.dev`,
or fix `CORS_ORIGINS` in the file later.

This creates `deploy/production.env` (readable only by you) with a random
`POSTGRES_PASSWORD` and `SECRET_KEY`. Open it and fill in every remaining `CHANGE_ME`:

```bash
nano deploy/production.env
```

(In nano: Ctrl+O, Enter to save; Ctrl+X to exit.)

**Already filled in, check them:**
- `ENVIRONMENT=production`. Keep it. The test-only shortcuts (showing login codes,
  skipping step-up checks, loading demo data) refuse to run in production.
- `API_HOST=api.constrix.app`, `BACKEND_URL=https://api.constrix.app`,
  `FRONTEND_URL=https://constrix.app`.
- `CORS_ORIGINS=https://constrix.app,https://constrix.pages.dev`: every address the
  frontend is served from, comma-separated, no trailing `/`.
- Postgres and worker limits for 4 vCPU / 8 GB (see "Postgres tuning").

**You fill in:**
- `OPENAI_API_KEY`: your OpenAI key.
- `FCM_PROJECT_ID`: the Firebase project ID (Firebase console → Project settings).
- **Email (Gmail SMTP).** Gmail does not accept your normal password from a server. Create
  an *App Password*:
  1. Google Account → **Security** → turn on **2-Step Verification** (required).
  2. Google Account → search **App passwords** → create one named `Constrix`.
  3. Google shows 16 letters like `abcd efgh ijkl mnop`.

  Then set:

  | Variable | Value |
  |---|---|
  | `SMTP_HOST` | `smtp.gmail.com` (already set) |
  | `SMTP_PORT` | `587` (already set) |
  | `SMTP_USE_TLS` | `true` (already set) |
  | `SMTP_USERNAME` | the Gmail address |
  | `SMTP_FROM_EMAIL` | the same Gmail address |
  | `SMTP_PASSWORD` | the 16 letters **without spaces** |

  If you change your Google password, Google deletes the App Passwords: create a new one.
- **First administrator (`BOOTSTRAP_ADMIN_*`).** A new database has no users. On start,
  the backend creates the first administrator from these three values:

  | Variable | Value |
  |---|---|
  | `BOOTSTRAP_ADMIN_EMAIL` | the admin's real email (a real domain, not `example.test`) |
  | `BOOTSTRAP_ADMIN_FULL_NAME` | the admin's name |
  | `BOOTSTRAP_ADMIN_PASSWORD` | a temporary password: 12+ characters with upper case, lower case and a digit |

  If a value is invalid, the backend does not start and its log says why
  (`bash deploy/compose.sh logs --tail 50 backend`). **Empty all three after the first login
  (step 8).** The first login makes you choose a new password. If the old values stay in the
  file, the next restart finds a password that no longer matches, and the backend can refuse
  to start.
  `BOOTSTRAP_ADMIN_RECOVER_PASSWORD=true` is only for resetting a lost admin password: set
  the three values plus this flag, deploy once, log in, then empty them all again.

Copy the Firebase service account from your computer (PowerShell, in the project folder):

```powershell
scp backend/secrets/fcm-service-account.json deploy@SERVER_IP:~/constrix/backend/secrets/
```

## 5. Point the API name at the server (Cloudflare DNS)

In Cloudflare: **constrix.app → DNS → Records → Add record**:

| Type | Name | IPv4 address | Proxy status |
|---|---|---|---|
| A | `api` | `SERVER_IP` | **DNS only** (grey cloud) |

Keep it **DNS only**. Caddy then gets the certificate directly from Let's Encrypt, and
uploads are not cut off at Cloudflare's 100 MB limit. Don't create a record for
`constrix.app` itself here; Cloudflare Pages does that in step 7.

Wait until the name resolves to the server's IP before deploying:

```powershell
Resolve-DnsName api.constrix.app
```

## 6. First deploy

On the server, as `deploy`:

```bash
cd ~/constrix
bash deploy/deploy.sh --no-pull
```

The first build takes about 5–10 minutes. When the script prints "API is healthy", check
from your computer (the certificate can take up to a minute the first time):

```powershell
curl.exe https://api.constrix.app/health
```

It must answer `{"status":"healthy"}`. If it times out:
- DNS: `Resolve-DnsName api.constrix.app` must show the server IP, and the record must
  be grey (DNS only).
- Firewall: `ssh root@SERVER_IP "ufw status"` must list 80 and 443.
- Logs: `bash deploy/compose.sh logs --tail 80 caddy` (certificate problems) and
  `... logs --tail 80 backend` (settings problems).

Check that every service is running:

```bash
bash deploy/compose.sh ps
```

`db`, `backend`, `worker` and `caddy` must be `Up`, with `db` and `backend` `(healthy)`.

## 7. Frontend on Cloudflare Pages

In Cloudflare: **Workers & Pages → Create → Pages → Connect to Git**, pick the repository:

- **Project name:** `constrix` → `https://constrix.pages.dev`. If the name is taken, Cloudflare
  shows another address; put that address in `CORS_ORIGINS` (step 4) and run
  `bash deploy/deploy.sh --no-pull` again.
- **Production branch:** `main`
- **Framework preset:** None
- **Root directory:** `frontend`
- **Build command:** `npm run build`
- **Build output directory:** `dist`
- **Environment variables** (Production):
  - `VITE_API_BASE_URL` = `https://api.constrix.app/api/v1`
  - `VITE_FIREBASE_API_KEY`, `VITE_FIREBASE_AUTH_DOMAIN`, `VITE_FIREBASE_PROJECT_ID`,
    `VITE_FIREBASE_MESSAGING_SENDER_ID`, `VITE_FIREBASE_APP_ID`, `VITE_FIREBASE_VAPID_KEY`:
    the same values as in your local `frontend/.env`

Node's version comes from `frontend/.nvmrc` and `legacy-peer-deps` from `frontend/.npmrc`.
If `VITE_API_BASE_URL` is missing, the build fails on purpose with a message saying so.
SPA routing works without extra setup.

**Custom domain:** the Pages project → **Custom domains → Set up a custom domain** →
`constrix.app`. Because the domain is on Cloudflare, it creates the DNS record and the
certificate by itself. (Optional: add `www.constrix.app` the same way, and add
`https://www.constrix.app` to `CORS_ORIGINS`.)

`VITE_*` values are built into the site. After changing one, open **Deployments** and
**Retry deployment** on the latest one.

## 8. First login

1. Open `https://constrix.app` and sign in with the `BOOTSTRAP_ADMIN_EMAIL` and
   `BOOTSTRAP_ADMIN_PASSWORD` from step 4.
2. Choose your new password when asked.
3. On the server, empty the three values (leave the names with nothing after `=`):

   ```bash
   nano deploy/production.env
   ```

   ```text
   BOOTSTRAP_ADMIN_EMAIL=
   BOOTSTRAP_ADMIN_PASSWORD=
   BOOTSTRAP_ADMIN_FULL_NAME=
   ```

4. Apply it: `bash deploy/deploy.sh --no-pull`.

## 9. Mobile app

Build the release with the production API (PowerShell, in the project folder):

```powershell
mobile_app\tool\build-release.ps1 -ApiBaseUrl https://api.constrix.app/api/v1
```

Then upload the `.aab` to Google Play. Release builds only talk HTTPS, so the API must be
working (step 6) first.

---

## Updating

- **Frontend:** every push to `main` is built and published by Pages.
- **Backend and worker:** after pushing, on the server:
  `cd ~/constrix && bash deploy/deploy.sh` (it takes a backup first).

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

`deploy/backup.sh` runs at 03:30 server time and before every deploy. It writes
`db-<stamp>.sql.gz`, `uploads-<stamp>.tar.gz` and `private_uploads-<stamp>.tar.gz` to
`/var/backups/constrix` and keeps the newest 7 of each (`BACKUP_KEEP=14` to keep more).
The restore commands are at the top of the script.

The backups live on the same server. They protect against mistakes, not against losing the
server. Copy one to your computer now and then:

```powershell
scp "deploy@SERVER_IP:/var/backups/constrix/db-*.sql.gz" .
```

## Postgres tuning and limits (4 vCPU / 8 GB)

Set in `docker-compose.prod.yml` and `deploy/production.env`:

| Setting | Value | Why |
|---|---|---|
| `shared_buffers` | 1GB | about 12% of RAM; the app and worker need the rest |
| `effective_cache_size` | 4GB | about half of RAM |
| `work_mem` | 16MB | per sort/hash, per query |
| `maintenance_work_mem` | 512MB | HNSW index builds and VACUUM, without starving the app |
| `autovacuum_work_mem` | 128MB | |
| `max_connections` | 100 | 2 API processes × 30 pooled + worker 30 = 90 at most |
| `shm_size` | 1gb | must be larger than `maintenance_work_mem` |
| `WEB_CONCURRENCY` | 2 | API processes; raising it needs a larger `max_connections` |
| `IFC_MAX_CONCURRENT_PROCESSING` | 1 | one IFC file at a time |
| `IFC_GEOMETRY_WORKERS` | 2 | half the cores for geometry |
| `IFC_PARSE_MEMORY_MB` | 1536 | memory cap for one IFC parse |

On a bigger plan (16 GB), set `PG_SHARED_BUFFERS=2GB`, `PG_EFFECTIVE_CACHE_SIZE=8GB`,
`PG_MAINTENANCE_WORK_MEM=1GB` in `deploy/production.env` and raise `IFC_PARSE_MEMORY_MB`
to 3072.

## Moving to another server

1. Create the new server (Ubuntu 22.04/24.04) and do steps 2–3 on it.
2. Clone the repository as `deploy` (step 4), but **copy** the old `deploy/production.env`
   and `backend/secrets/` instead of running `init-env.sh`, so the database password and
   `SECRET_KEY` stay the same (existing logins keep working).
3. `bash deploy/deploy.sh --no-pull`, then restore the latest database and uploads backups
   from the old server (commands at the top of `deploy/backup.sh`) and run
   `bash deploy/compose.sh restart backend worker`.
4. Change the `api` A record in Cloudflare to the new IP. Nothing else changes.

## Limits

- Maximum upload: 95 MB (`IFC_MAX_FILE_MB`, `INGESTION_MAX_FILE_MB`).
- Contabo keeps the IP for the life of the server. If you cancel the server, you get a new
  IP and only need to update the `api` A record.

---

## Appendix: Oracle Cloud (optional)

The same files work on an Oracle Cloud "Always Free" Ampere VM (VM.Standard.A1.Flex, arm64),
when capacity is available in your home region. The differences:

- Oracle logs you in as `ubuntu` (not root): run `sudo bash ~/setup-server.sh`.
- Oracle has a cloud firewall: on the instance's subnet → **Security Lists**, add ingress
  rules for TCP 80, TCP 443 and UDP 443 from `0.0.0.0/0`.
- Oracle's Ubuntu image has its own iptables rules that reject everything except SSH. The
  setup script detects them and opens 80/443 there instead of using ufw.
- With 12 GB RAM, use the 16 GB values from "Postgres tuning" scaled down:
  `PG_SHARED_BUFFERS=2GB`, `PG_EFFECTIVE_CACHE_SIZE=6GB`.
- Oracle may reclaim idle Always Free instances; a Pay As You Go account is not subject to
  that.
