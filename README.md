# JCA-DPRS – Jigjiga City Administration · District Performance Reporting System

Daily data collection from the six districts (degmo) of Jigjiga, automatic roll-up
(day → week → month → quarter → year, Ethiopian and Gregorian calendars), weighted scoring
and ranking, a leadership dashboard and official reports (PDF / DOCX / PPTX), in
**Somali (default), Amharic and English**.

| Guide | Language |
|---|---|
| [docs/so/hagaha-maamulaha.md](docs/so/hagaha-maamulaha.md) – administrator guide | Somali |
| [docs/so/hagaha-isticmaalaha.md](docs/so/hagaha-isticmaalaha.md) – user guide (Mayor, Deputy, officers) | Somali |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) – design, data model, scoring formulas | English |
| [docs/SECURITY-AND-PILOT.md](docs/SECURITY-AND-PILOT.md) – security controls, pen-test and pilot checklist | English |

> **Placeholder data.** The seed contains *placeholder* district names, sectors, indicators
> and targets. Replace them with the official list (names, logo, indicators, targets) before
> loading production data – see “Loading official data” below.

---

## 1. Components

```
                 Internet (TLS 1.3/1.2, HSTS)
                          │
                       nginx ── rate limits, security headers, /api → Django, / → Next.js
              ┌───────────┴────────────┐
          frontend (Next.js PWA)    backend (Django 5.2 LTS + DRF, gunicorn)
                                       │        │          │
                            PostgreSQL 18 (RLS) Redis   encrypted file volume   ClamAV
                                       │        │
                           worker / beat (Celery)          backup (pg_basebackup, pg_dump, gpg)
```

All services except nginx are on an `internal` Docker network with no internet access.

## 2. Requirements

* A Linux server **hosted in Ethiopia** (e.g. Ethio Telecom data centre or a government DC):
  4 vCPU, 8 GB RAM, 200 GB SSD for data + a **separate disk** for backups.
* Docker Engine 25+ with the Compose plugin.
* A DNS name (e.g. `dprs.jigjiga.gov.et`) pointing to the server; ports 80/443 open.
* An off-site S3-compatible bucket (another government site) for the third backup copy.
* SMTP account, optional bulk-SMS gateway and Telegram bot for notifications.

### Encryption at rest
The application encrypts attachments, reports and archives with AES-256-GCM and backups with
GPG AES-256. **The database volume itself must be on an encrypted disk**:
create the Docker data directory on a LUKS2 volume (`cryptsetup luksFormat --type luks2
--cipher aes-xts-plain64 --key-size 512`) and do the same for the backup disk.

## 3. Installation

### Quick install (fresh Ubuntu 22.04+ server, 2+ cores, 4+ GB RAM)

```bash
curl -fsSL https://raw.githubusercontent.com/mascuud11456/jigjiga-city-district-performance-reporting-system/main/ops/install.sh -o install.sh
```

```bash
sudo bash install.sh --domain dprs.jigjiga.gov.et --email it@jigjiga.gov.et
```

Without `--domain` the address is `<server-ip-with-dashes>.sslip.io`, which works without
any DNS set-up. The script adds swap, installs Docker, opens ports 22/80/443, writes new
secrets and `.env`, gets a Let's Encrypt certificate, builds and starts the stack, and creates
the first System Administrator. The manual steps below do the same by hand.

### Manual install

```bash
git clone <repository> /opt/jca-dprs
```

```bash
cd /opt/jca-dprs && ./ops/gen-secrets.sh
```

`gen-secrets.sh` writes `secrets/*` (mode 600) and prints values for `.env`.

```bash
cp .env.example .env && chmod 600 .env
```

Edit `.env`: paste the generated values, set the host name in `DJANGO_ALLOWED_HOSTS`,
`DJANGO_CSRF_TRUSTED_ORIGINS`, `JCA_PUBLIC_BASE_URL`, and fill in SMTP/SMS/Telegram and the
off-site bucket.

**Store an offline, sealed copy** of `JCA_FILE_ENCRYPTION_KEY` and `secrets/backup_passphrase`.
Without them, attachments and backups cannot be decrypted.

### First TLS certificate (Let's Encrypt)

Use the webroot method (as step 7 of `ops/install.sh` does: a temporary Nginx on port 80
serves the `certbot-www` volume) so that the `certbot` service can renew automatically
afterwards:

```bash
docker compose run --rm --no-deps --entrypoint certbot certbot certonly --webroot -w /var/www/certbot -d dprs.jigjiga.gov.et --cert-name dprs --agree-tos -m it@jigjiga.gov.et
```
 If the server is not reachable from
the internet, place a certificate from the government CA in the `letsencrypt` volume under
`live/dprs/` instead.

### Start

```bash
docker compose build
```

```bash
docker compose up -d
```

The `migrate` service applies database migrations (including RLS policies and partitions) and exits.

### Reference data and first administrator

```bash
docker compose run --rm backend python manage.py seed
```

`seed` loads the districts, sectors, indicators and targets. It is idempotent; edit
`apps/common/management/commands/seed.py` (or use the admin panel) for the official list.
**Never use `--demo-days` in production.**

```bash
docker compose run --rm backend python manage.py create_user --username admin1 --role admin --email it@jigjiga.gov.et
```

The password is prompted (min. 12 characters). Log in at `https://<host>/login`, enrol an
authenticator app (TOTP) and create the other accounts at `https://<host>/admin/`
(Mayor, Deputy Mayor, one District Data Officer per district).

## 4. Operations

| What | When | Where |
|---|---|---|
| Aggregation (day→year) | hourly :10 | Celery beat `aggregate-recent` |
| Scoring and ranking | hourly :20 | `evaluate-periods` |
| Deadline reminders | 16:00 and 17:00 EAT | `deadline-reminder` |
| Late / missing alerts | 18:15 EAT | `late-missing-alerts` |
| Low-score (<60) alerts | 07:30 EAT | `low-score-alerts` |
| Disk monitor (70/85/95 %) | every 15 min | `disk-monitor` |
| Cleanup (expired reports, logs >90 days) | 01:30 | `nightly-cleanup` |
| Archive raw data > 2 years | 1st of month | `archive-raw-data` |
| Next year partitions | 1st of month | `ensure-partitions` |
| Audit hash-chain check | 00:45 | `audit-chain-verify` |
| Backup daily incremental (30 d) / weekly full (12 w) / monthly (12 m) | 00:15 / Sun / 1st | `backup` container |
| Automated restore test | 2nd of month | `verify-restore.sh` |

### Backups and restore
Backups are GPG-encrypted, written to `BACKUP_HOST_DIR` (second disk) and copied to
`OFFSITE_REMOTE` (third copy, 3-2-1 rule). Incremental backups use PostgreSQL 17+
`pg_basebackup --incremental`. Stored files (attachments, report files, archives; already
encrypted by the application) are copied nightly to `BACKUP_HOST_DIR/objects` and off-site.

```bash
docker compose exec backup backup.sh logical
```

```bash
docker compose exec backup verify-restore.sh
```

`verify-restore.sh` restores the newest dump into a scratch database, compares row counts and
checks the audit hash chain. Full restore procedures (logical and physical/point-in-time):
see the usage header of `ops/backup/restore.sh` and the Somali administrator guide, section 7.

### Updating

```bash
git pull && docker compose build && docker compose up -d
```

## 5. Development

```bash
cd backend && pip install -r requirements.txt -r requirements-dev.txt
```

Needs PostgreSQL 16+ with an application role that is **not** superuser and has no BYPASSRLS
(e.g. `jca_app`), and Redis.

```bash
cd backend && JCA_TESTING=1 python3 manage.py test tests
```

```bash
cd backend && DJANGO_DEBUG=1 python3 manage.py migrate && DJANGO_DEBUG=1 python3 manage.py seed --users --demo-days 120 --password "Dev-Pass-2026!"
```

```bash
cd backend && DJANGO_DEBUG=1 DJANGO_CSRF_TRUSTED_ORIGINS=http://localhost:3000 python3 manage.py runserver 127.0.0.1:8000
```

```bash
cd frontend && npm install && BACKEND_URL=http://127.0.0.1:8000 npm run dev
```

Open `http://localhost:3000` (not `127.0.0.1`: the Next dev server blocks other origins).
Dependency scanning: `pip-audit -r backend/requirements.txt`, `bandit -r backend/apps`,
`npm audit --omit=dev` in `frontend/`.

## 6. Loading official data

Before production, the City Administration must supply:

1. official names of the six districts (Somali, Amharic, English) and their numbers 1–6;
2. the city logo (PNG/SVG) – replaces `backend/apps/reports/templates/reports/logo-placeholder.png`
   (or upload it in *Report templates* in the admin panel);
3. the indicator list per sector: names in three languages, unit, direction (higher/lower is
   better), aggregation (SUM/AVG/LAST/MAX), weight, frequency, required flag;
4. targets per district per period (yearly EFY targets are enough; monthly/quarterly are
   derived pro-rata unless given explicitly).

## 7. Rollout plan

1. Design and set-up → 2. auth/RBAC/submission → 3. aggregation/scoring/dashboard → 4. reports
→ 5. **security testing + pilot with 2 districts** (4 weeks, see `docs/SECURITY-AND-PILOT.md`)
→ 6. rollout to all 6 districts.
