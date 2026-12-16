import hashlib
import json

from django.db import transaction
from django.utils import timezone

from .models import AuditLog

AUDIT_DB = "audit"
GENESIS = "0" * 64
_LOCK_KEY = 7_241_001  # advisory lock serialising the hash chain


def _canonical(entry: dict) -> str:
    return json.dumps(entry, sort_keys=True, separators=(",", ":"), default=str, ensure_ascii=False)


def compute_hash(prev_hash: str, fields: dict) -> str:
    return hashlib.sha256((prev_hash + _canonical(fields)).encode()).hexdigest()


_HASHED = ["created_at", "user_id", "username", "role", "district_id", "action", "outcome",
           "object_type", "object_id", "ip", "user_agent", "path", "details"]


def _fields_of(row: AuditLog) -> dict:
    data = {f: getattr(row, f) for f in _HASHED}
    data["created_at"] = row.created_at.isoformat()
    return data


def client_ip(request):
    # Nginx overwrites X-Real-IP with the real peer address; never trust X-Forwarded-For blindly.
    return request.META.get("HTTP_X_REAL_IP") or request.META.get("REMOTE_ADDR")


def log_event(action, request=None, user=None, outcome="SUCCESS", obj=None, object_type="",
              object_id="", district_id=None, details=None):
    user = user or (getattr(request, "user", None) if request else None)
    authed = bool(user and getattr(user, "is_authenticated", False))
    if obj is not None:
        object_type = object_type or obj.__class__.__name__
        object_id = object_id or str(obj.pk)
    row = AuditLog(
        created_at=timezone.now(),
        user_id=user.pk if authed else None,
        username=user.username if authed else "",
        role=getattr(user, "role", "") if authed else "",
        district_id=district_id if district_id is not None else (getattr(user, "district_id", None) if authed else None),
        action=action,
        outcome=outcome,
        object_type=object_type,
        object_id=str(object_id or ""),
        ip=client_ip(request) if request else None,
        user_agent=(request.META.get("HTTP_USER_AGENT", "")[:256] if request else ""),
        path=(request.path[:256] if request else ""),
        details=json.loads(_canonical(details or {})),
    )
    with transaction.atomic(using=AUDIT_DB):
        from django.db import connections

        with connections[AUDIT_DB].cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(%s)", [_LOCK_KEY])
            cur.execute("SELECT set_config('app.role', 'system', true)")
        last = AuditLog.objects.using(AUDIT_DB).order_by("-id").values_list("hash", flat=True).first()
        row.prev_hash = last or GENESIS
        row.hash = compute_hash(row.prev_hash, _fields_of(row))
        row.save(using=AUDIT_DB)
    return row


def verify_chain(using=AUDIT_DB):
    """Return (ok, first_bad_id). Walks the whole chain in id order."""
    from django.db import connections

    with transaction.atomic(using=using):
        with connections[using].cursor() as cur:
            cur.execute("SELECT set_config('app.role', 'system', true)")
        prev = GENESIS
        for row in AuditLog.objects.using(using).order_by("id").iterator(chunk_size=2000):
            if row.prev_hash != prev or compute_hash(prev, _fields_of(row)) != row.hash:
                return False, row.id
            prev = row.hash
    return True, None
