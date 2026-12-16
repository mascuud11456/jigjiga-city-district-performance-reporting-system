from celery import shared_task
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.catalog.models import District, SystemSettings
from apps.common import periods as P
from apps.common.dbctx import system_context
from apps.common.i18n import t
from apps.submissions.models import Submission
from apps.submissions.schedule import EAT, is_working_day

from .models import Notification
from .service import notify, notify_leaders


@shared_task(autoretry_for=(Exception,), retry_backoff=60, max_retries=5)
def deliver(notification_id):
    from .service import send

    n = Notification.objects.select_related("user").get(pk=notification_id)
    if n.status == "SENT":
        return
    try:
        send(n)
        n.status, n.sent_at, n.error = "SENT", timezone.now(), ""
    except Exception as exc:  # noqa: BLE001
        n.status, n.error = "FAILED", str(exc)[:300]
        n.save()
        raise
    n.save()


def _submitted_today(today):
    with system_context():
        return set(Submission.objects.filter(report_date=today, form_type="DAILY", is_current=True)
                   .values_list("district_id", flat=True))


@shared_task
def deadline_reminders():
    cfg = SystemSettings.load()
    today = timezone.now().astimezone(EAT).date()
    if not is_working_day(today, cfg):
        return 0
    done = _submitted_today(today)
    officers = User.objects.filter(role=Role.OFFICER, is_active=True).exclude(district_id__in=done)
    for u in officers:
        notify([u], "deadline_reminder", "JCA-DPRS",
               f"{t('status.missing', u.language)}: {today.isoformat()} — "
               f"deadline {cfg.daily_deadline.strftime('%H:%M')} EAT")
    return officers.count()


@shared_task
def late_missing_alerts():
    cfg = SystemSettings.load()
    today = timezone.now().astimezone(EAT).date()
    if not is_working_day(today, cfg):
        return []
    done = _submitted_today(today)
    missing = list(District.objects.filter(is_active=True).exclude(id__in=done))
    for d in missing:
        notify(User.objects.filter(role=Role.OFFICER, district=d, is_active=True), "missing_submission",
               "JCA-DPRS", f"{t('status.missing')}: {d.name_so} {today.isoformat()}")
    if missing:
        notify_leaders("missing_submission", f"{len(missing)} degmo ayaan gudbin – {today.isoformat()}",
                       ", ".join(d.name_so for d in missing))
    return [d.code for d in missing]


@shared_task
def low_score_alerts():
    from apps.analytics.models import Evaluation

    cfg = SystemSettings.load()
    period = P.previous(P.period_for(timezone.now().astimezone(EAT).date(), P.WEEK))
    with system_context():
        low = list(Evaluation.objects.filter(period_key=period.key, composite__lt=cfg.low_score_threshold)
                   .select_related("district"))
    if low:
        notify_leaders("low_score", f"Dhibco hooseeya ({period.key})",
                       "; ".join(f"{e.district.name_so}: {e.composite}%" for e in low))
    return len(low)
