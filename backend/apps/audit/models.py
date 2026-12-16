from django.db import models


class AuditLog(models.Model):
    """
    Append-only, hash-chained audit trail. UPDATE/DELETE are rejected by a
    database trigger; each row's hash covers the previous row's hash, so any
    tampering breaks the chain (verified nightly by verify_audit_chain).

    Deliberately no foreign keys: entries must survive user deactivation and
    are written on a separate DB connection ("audit") that commits even when
    the request transaction is rolled back.
    """

    id = models.BigAutoField(primary_key=True)
    created_at = models.DateTimeField()
    user_id = models.BigIntegerField(null=True)
    username = models.CharField(max_length=150, blank=True)
    role = models.CharField(max_length=32, blank=True)
    district_id = models.BigIntegerField(null=True)
    action = models.CharField(max_length=64, db_index=True)
    outcome = models.CharField(max_length=16, default="SUCCESS")
    object_type = models.CharField(max_length=64, blank=True)
    object_id = models.CharField(max_length=64, blank=True)
    ip = models.GenericIPAddressField(null=True)
    user_agent = models.CharField(max_length=256, blank=True)
    path = models.CharField(max_length=256, blank=True)
    details = models.JSONField(default=dict)
    prev_hash = models.CharField(max_length=64)
    hash = models.CharField(max_length=64)

    class Meta:
        db_table = "audit_log"
        ordering = ["id"]
        indexes = [models.Index(fields=["created_at"]), models.Index(fields=["user_id", "created_at"])]
