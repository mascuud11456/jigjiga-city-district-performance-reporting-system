from django.db import models


class StorageAlertState(models.Model):
    """Highest threshold already alerted per monitored target (avoids alert storms)."""

    target = models.CharField(max_length=200, unique=True)
    level = models.PositiveSmallIntegerField(default=0)
    percent = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    updated_at = models.DateTimeField(auto_now=True)


class ArchiveRecord(models.Model):
    kind = models.CharField(max_length=32)  # raw_values | audit_log
    period = models.CharField(max_length=16)
    storage_key = models.CharField(max_length=200)
    row_count = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
