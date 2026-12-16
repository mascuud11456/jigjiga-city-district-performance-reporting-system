from celery import shared_task

from .service import log_event, verify_chain


@shared_task
def verify_audit_chain():
    ok, bad_id = verify_chain()
    if not ok:
        from apps.notifications.service import notify_admins

        log_event("AUDIT_CHAIN_BROKEN", outcome="FAILURE", details={"first_bad_id": bad_id})
        notify_admins("security", "Audit log integrity failure", f"Hash chain broken at entry {bad_id}.")
    return ok
