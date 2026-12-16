# Security controls, pre-go-live testing and pilot plan

## 1. Controls (OWASP ASVS Level 2)

| Area | Control | Where |
|---|---|---|
| Transport | TLS 1.3 / 1.2 only, HSTS 2 years + preload, OCSP stapling | `ops/nginx/nginx.conf` |
| Passwords | Argon2id, ≥ 12 characters, common/similar password checks | `config/settings.py` |
| MFA | mandatory; TOTP for Mayor, Deputy, Admin; TOTP or e-mail code for officers | `apps/accounts/views.py` |
| Lockout | 5 failures (password or MFA) → locked 15 min, checked before the password | `User.register_failed_login` |
| Sessions | 15 min idle timeout (server + client), HttpOnly, Secure, SameSite=Strict, `__Host-` cookie | `IdleTimeoutMiddleware` |
| CSRF / XSS / SQLi | Django CSRF (session-stored token), React escaping, per-request nonce CSP with `strict-dynamic`, ORM only | `src/proxy.ts`, `SecurityHeadersMiddleware` |
| Rate limiting | nginx zones + DRF throttles (login 10/min) | |
| Authorisation | DRF permissions + PostgreSQL RLS (FORCE) + immutability triggers | see ARCHITECTURE §1 |
| Encryption at rest | LUKS disk, AES-256-GCM files, MinIO SSE, GPG AES-256 backups | |
| Secrets | `.env` (600) + Docker secrets; nothing in the repository | `ops/gen-secrets.sh` |
| Downloads | signed, user-bound, 10-minute links | `apps/submissions/views.py` |
| Uploads | MIME sniffing, size, PDF active-content check, ClamAV, executables rejected | `apps/submissions/attachments.py` |
| Audit | append-only hash chain, nightly verification, every login/view/export/submit/change | `apps/audit` |
| Admin | optional IP allowlist (`JCA_ADMIN_IP_ALLOWLIST`), OTP-protected admin site | |
| Deletion | two-person rule: Admin requests, Mayor approves (never the requester) | `service.decide_deletion` |
| Containers | non-root users, read-only root FS, no-new-privileges, internal network | `docker-compose.yml` |

## 2. Acceptance tests (automated: `JCA_TESTING=1 python3 manage.py test tests`)

| Requirement | Test |
|---|---|
| Cross-district access → 403 + audit | `test_access_control` |
| Officer cannot open dashboard / reports | `test_access_control` |
| 5 wrong passwords → locked 15 min | `test_auth` |
| Locked submission not editable without approved correction | `test_submissions` |
| Monthly DOCX / PDF / PPTX generated | `test_reports_and_ops` |
| Composite (82, 95, 100) = 86.65 “Good” | `test_calendar_and_scoring` |
| Disk alert at 70 % | `test_reports_and_ops` |
| Session ends after 15 min idle | `test_auth` |
| Download link expires after 10 min | `test_reports_and_ops` |
| Restore from backup | `ops/backup/verify-restore.sh` (run monthly by cron) |

## 3. Before go-live

- [ ] Independent penetration test (external + authenticated, every role); fix all high/critical.
- [ ] `pip-audit`, `bandit -r backend/apps`, `npm audit --omit=dev`: no unresolved high findings.
- [ ] TLS check (e.g. testssl.sh) grade A; HSTS active.
- [ ] Verify the DB role used by the app: `SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname='jca_app'` → both false.
- [ ] Full restore drill on a separate machine (logical and physical) and time it.
- [ ] Encryption key and backup passphrase stored offline in two places.
- [ ] Admin IP allowlist configured; default/demo accounts absent.
- [ ] Translations reviewed by native Somali and Amharic speakers.
- [ ] Official districts, logo, indicators and targets loaded and checked by the Mayor's office.

## 4. Pilot (2 districts, 4 weeks)

| Week | Activity | Exit criterion |
|---|---|---|
| 0 | Train the 2 officers, Mayor's office and admin (Somali guides) | all accounts enrolled in MFA |
| 1–2 | Daily submissions in parallel with the paper process | ≥ 90 % on-time, data matches paper |
| 3 | First weekly + monthly reports, one correction and one deletion drill | reports approved; workflows complete |
| 4 | Review: usability, indicator definitions, targets, performance, incidents | sign-off by Mayor; issue list closed |

Then roll out to the remaining four districts (train, enrol, two weeks of close support).
