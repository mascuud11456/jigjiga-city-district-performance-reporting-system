# JCA-DPRS – architecture and design

## 1. Roles and access

| Capability | Mayor | Deputy Mayor | System Admin | District Officer |
|---|---|---|---|---|
| Submit data | – | – | – | own district only (bound to account) |
| See own receipts / status | – | – | – | ✔ |
| Read submitted data, dashboard, rankings | ✔ all | ✔ all | ✔ all (read-only) | ✖ 403 |
| Generate / export reports | ✔ | ✔ | ✔ | ✖ 403 |
| Approve official reports and corrections | ✔ | only while delegated by the Mayor | ✖ | ✖ |
| Users, districts, sectors, indicators, targets, weights, deadlines, settings | – | – | ✔ (`/admin/`) | – |
| Reopen a correction request | – | – | ✔ | – |
| Deletion (two-person rule) | approves | – | requests | – |

Enforcement happens in three independent layers:

1. **API** – DRF permission classes (`apps/accounts/permissions.py`) and `guard_district()`.
   Every denial returns **403** and writes `ACCESS_DENIED` / `CROSS_DISTRICT_DENIED` to the
   audit log (`apps/common/exceptions.py`), even though the request transaction is rolled back
   (the audit log uses its own autocommit connection).
2. **Database** – PostgreSQL Row-Level Security with `FORCE ROW LEVEL SECURITY` on every data
   table (`apps/ops/migrations/0002_row_level_security.py`). The middleware sets
   `app.role`, `app.district_id` and `app.user_id` for each request; policies call
   `app_is_reader()` / `app_is_own_district()`. The application role has no BYPASSRLS.
3. **Triggers** – submitted rows are immutable (`submission_lock_guard`): the only permitted
   update is `is_current → false, status → SUPERSEDED` performed by an approved correction.
   The audit table rejects UPDATE/DELETE/TRUNCATE.

## 2. Data model (main tables)

* `catalog_district`, `catalog_sector`, `catalog_indicator` (names so/am/en, unit, direction,
  aggregation SUM/AVG/LAST/MAX, weight, frequency DAILY/WEEKLY/MONTHLY, required),
  `catalog_target` (district × indicator × period key), `catalog_systemsettings` (singleton).
* `submissions_submission` – one *current* row per district × form type × slot (partial unique
  index), receipt `JJG-D{n}-YYYYMMDD-###`, SHA-256 `content_hash`, `is_late`, `version`,
  `previous` (correction chain).
* `submission_value` – one row per value, **range-partitioned by year** on `report_date`
  (≈ 110 000 rows/year). Partitions are created a year ahead; partitions older than two years
  are exported to an encrypted archive and dropped, while aggregates stay.
* `analytics_aggregate` – sum, count, max, last per district × indicator × period, so every
  roll-up is exact: DAY ← raw, WEEK/MONTH ← DAY, QUARTER ← MONTH, YEAR ← QUARTER.
* `analytics_evaluation` – performance, timeliness, completeness, composite, band, rank,
  rank change per district × period.
* `reports_report` (frozen data snapshot, reference number, verify token), `reports_reportfile`.
* `audit_auditlog` – append-only, `hash = SHA-256(prev_hash ‖ canonical JSON)`.

## 3. Calendars and periods

Period keys: `D2026-12-16`, `W2026-51`, `GM2026-12`, `EM2019-04`, `GQ2026-4`, `EQ2019-2`,
`EFY2019`, `GY2026`.

Ethiopian fiscal year **EFY N = Hamle 1 (year N-1) … Sene 30 (year N)**:
Q1 Hamle–Nehase–Meskerem (+Pagume), Q2 Tikimt–Hidar–Tahsas, Q3 Tir–Yekatit–Megabit,
Q4 Miyazya–Ginbot–Sene. Conversion uses the Julian Day Number (`apps/common/ethcal.py`).

## 4. Scoring (`apps/analytics/scoring.py`)

* Achievement = actual ÷ target × 100; for *lower is better* = target ÷ actual × 100
  (actual = 0 → 120). Capped at 120.
* Performance P = Σ(weight × achievement) ÷ Σ weight (indicators with a target).
* Timeliness T = on-time submissions ÷ expected submissions × 100.
* Completeness C = required values filled ÷ required values expected × 100.
* **Composite = 0.70 P + 0.15 T + 0.15 C** (weights configurable).
  Example: P 82, T 95, C 100 → 57.40 + 14.25 + 15.00 = **86.65 → Good (Wanaagsan)**.
* Bands: ≥ 90 Excellent (Aad u wanaagsan) · 75–89.99 Good (Wanaagsan) · 60–74.99 Satisfactory
  (Dhexdhexaad) · 50–59.99 Low (Hooseeya) · < 50 Very low (Aad u hooseeya).
* Rank 1–6 by composite; ties broken by timeliness, then completeness; change vs previous period.

Targets: an exact-period target wins; otherwise the smallest enclosing period's target is
pro-rated (working days for daily indicators, calendar days otherwise, and by elapsed fraction
for a period in progress) for SUM indicators.

## 5. Submission flow

1. Officer opens `/submit`; the form is generated from active indicators. The district comes
   from the account – it is never a request parameter.
2. Drafts are stored offline in IndexedDB, encrypted with a non-extractable AES-GCM key, and
   synced when online (PWA, service worker never caches API responses).
3. Server validation: required, ranges, duplicates, back-fill window, outliers (> 3 × the
   district's 3-month average are flagged, not rejected).
4. Attachment (PDF/JPG/PNG ≤ 5 MB): magic-byte check, active-content PDF rejection, ClamAV
   scan (fails closed), images → WebP ≤ 1600 px, AES-256-GCM, district quota (alert at 80 %).
5. Lock, receipt, SHA-256 hash, audit entry. Late if after the deadline (default 18:00 EAT).

Correction: officer request (reason) → admin reopen → officer enters corrected values →
Mayor (or delegated Deputy) approves → new version v+1; the old version is kept as SUPERSEDED.

## 6. Reports

Snapshot data is frozen at creation, then rendered on demand into PDF (WeasyPrint), DOCX
(python-docx) or PPTX (python-pptx) with Matplotlib charts (bar, trend, radar). Each file
carries the reference number, both dates, “SIR / CONFIDENTIAL”, TOC, executive summary,
banded ranking table, sector tables, challenges, automatic recommendations (< 60 %), signature
block, page X of Y, a watermark with the downloader's name and time, and a QR code linking to
`/verify/<token>/`. Generated files are cached 30 days; Mayor-approved official copies are kept
permanently. Downloads use signed links bound to the user that expire after 10 minutes.

## 7. Storage budget

| Item | Volume / year | Control |
|---|---|---|
| Raw values | ~110 k rows (< 50 MB) | yearly partitions; archive after 2 years |
| Aggregates / evaluations | < 20 MB | kept forever |
| Attachments | quota per district | WebP compression, 80 % alert |
| Reports | cache only | 30-day expiry; official copies kept |
| Logs | – | rotated, deleted after 90 days |
| Audit log | ~ 1 M rows | never deleted |
| Backups | 30 daily + 12 weekly + 12 monthly | pruned by `backup.sh` |
