"""
Storage-never-fills-up jobs (spec §8).
"""
import gzip
import io
import json
import logging
import shutil
from datetime import date, timedelta

from celery import shared_task
from psycopg import sql as pgsql
from django.conf import settings
from django.contrib.sessions.models import Session
from django.db import connection, transaction
from django.utils import timezone

from apps.audit.service import log_event
from apps.common import crypto, storage
from apps.common.dbctx import system_context

from .models import ArchiveRecord, StorageAlertState

log = logging.getLogger(__name__)


def usage_percent(path):
    u = shutil.disk_usage(path)
    return u.used / u.total * 100 if u.total else 0.0


def check_target(target, percent):
    """Alert when a threshold (70/85/95) is crossed upwards; re-arm when usage drops."""
    from apps.notifications.service import notify_admins

    level = max([th for th in settings.DISK_ALERT_THRESHOLDS if percent >= th], default=0)
    state, _ = StorageAlertState.objects.get_or_create(target=target)
    fired = None
    if level > state.level:
        sev = {70: "WARNING", 85: "HIGH", 95: "CRITICAL"}.get(level, "INFO")
        notify_admins("storage", f"[{sev}] Disk {target} at {percent:.1f}%",
                      f"Storage target {target} has reached {percent:.1f}% (threshold {level}%).")
        log_event("STORAGE_ALERT", details={"target": target, "percent": round(percent, 2), "threshold": level})
        fired = level
    state.level, state.percent = level, round(percent, 2)
    state.save()
    return fired


@shared_task
def disk_monitor():
    return {p: check_target(p, usage_percent(p)) for p in settings.DISK_MONITOR_PATHS}


@shared_task
def nightly_cleanup():
    from apps.notifications.models import Notification
    from apps.reports.models import ReportFile

    now = timezone.now()
    removed = 0
    with transaction.atomic(), system_context():
        for f in ReportFile.objects.filter(is_official=False, expires_at__lt=now):
            storage.backend().delete(settings.S3_BUCKET_REPORTS, f.storage_key)
            f.delete()
            removed += 1
    Session.objects.filter(expire_date__lt=now).delete()
    Notification.objects.filter(created_at__lt=now - timedelta(days=settings.LOG_RETENTION_DAYS)).delete()
    log_event("NIGHTLY_CLEANUP", details={"report_files_removed": removed})
    return removed


@shared_task
def ensure_partitions(years_ahead=2):
    this_year = timezone.now().year
    with connection.cursor() as cur:
        for y in range(this_year, this_year + years_ahead + 1):
            cur.execute(f"CREATE TABLE IF NOT EXISTS submission_value_y{int(y)} PARTITION OF submission_value "
                        f"FOR VALUES FROM ('{int(y)}-01-01') TO ('{int(y) + 1}-01-01')")
    return True


@shared_task
def archive_old_raw_data():
    """
    Move yearly partitions of raw values older than RAW_DATA_RETENTION_YEARS to an
    encrypted, gzip-compressed JSONL object in the archive bucket, then detach and
    drop the partition. Aggregates (all periods) stay in the database. Running the
    aggregation first guarantees the summaries are complete.
    """
    from apps.analytics.aggregation import run_aggregation

    cutoff_year = timezone.now().year - settings.RAW_DATA_RETENTION_YEARS
    archived = []
    with connection.cursor() as cur:
        cur.execute("SELECT c.relname FROM pg_inherits i JOIN pg_class c ON c.oid = i.inhrelid "
                    "JOIN pg_class p ON p.oid = i.inhparent WHERE p.relname = 'submission_value'")
        partitions = [r[0] for r in cur.fetchall()]
    for name in sorted(partitions):
        if not name.startswith("submission_value_y"):
            continue
        year = int(name.rsplit("y", 1)[1])
        if year >= cutoff_year:
            continue
        run_aggregation(date(year, 1, 1), date(year, 12, 31))
        with transaction.atomic(), system_context():
            buf = io.BytesIO()
            count = 0
            with gzip.GzipFile(fileobj=buf, mode="wb") as gz, connection.cursor() as cur:
                cur.execute(pgsql.SQL("SELECT row_to_json(t)::text FROM {} t ORDER BY id").format(pgsql.Identifier(name)))
                for (line,) in cur:
                    gz.write(line.encode() + b"\n")
                    count += 1
            data = buf.getvalue()
            key = f"raw_values/{year}.jsonl.gz.enc"
            storage.put_encrypted(settings.S3_BUCKET_ARCHIVE, key, data)
            ArchiveRecord.objects.create(kind="raw_values", period=str(year), storage_key=key, row_count=count,
                                         sha256=crypto.sha256_hex(data))
            with connection.cursor() as cur:
                cur.execute("SET CONSTRAINTS ALL IMMEDIATE")  # flush deferred FK checks before DDL
                cur.execute(f"ALTER TABLE submission_value DETACH PARTITION {name}")
                cur.execute(f"DROP TABLE {name}")
        log_event("RAW_DATA_ARCHIVED", details={"year": year, "rows": count, "key": key})
        archived.append(year)
    return archived
