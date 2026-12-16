"""
Notification dispatch. Every notification is stored (in-app inbox) and sent
asynchronously on the channels the user can receive: e-mail, SMS (generic
HTTP gateway, e.g. the Ethio Telecom bulk-SMS API) and Telegram.
"""
import json
import logging
import urllib.request

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Role, User

from .models import Notification

log = logging.getLogger(__name__)


def channels_for(user):
    ch = ["inapp"]
    if user.email:
        ch.append("email")
    if user.phone and settings.SMS_GATEWAY_URL:
        ch.append("sms")
    if user.telegram_chat_id and settings.TELEGRAM_BOT_TOKEN:
        ch.append("telegram")
    return ch


def notify(users, category, subject, body, channels=None):
    created = []
    for user in users:
        for ch in channels or channels_for(user):
            created.append(Notification.objects.create(user=user, channel=ch, category=category,
                                                       subject=subject[:200], body=body,
                                                       status="SENT" if ch == "inapp" else "PENDING",
                                                       sent_at=timezone.now() if ch == "inapp" else None))
    ids = [n.id for n in created if n.channel != "inapp"]
    if ids:
        from .tasks import deliver

        transaction.on_commit(lambda: [deliver.delay(i) for i in ids])
    return created


def notify_role(roles, category, subject, body):
    return notify(User.objects.filter(role__in=roles, is_active=True), category, subject, body)


def notify_admins(category, subject, body):
    return notify_role([Role.ADMIN], category, subject, body)


def notify_leaders(category, subject, body):
    return notify_role([Role.MAYOR, Role.DEPUTY_MAYOR], category, subject, body)


def _post_json(url, payload, headers=None):
    if not url.lower().startswith("https://"):
        raise ValueError("Notification gateways must use https")
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=15) as resp:  # nosec B310 - https enforced above
        return resp.status


def send(notification: Notification):
    u = notification.user
    if notification.channel == "email":
        send_mail(notification.subject, notification.body, settings.DEFAULT_FROM_EMAIL, [u.email])
    elif notification.channel == "sms":
        _post_json(settings.SMS_GATEWAY_URL, {"to": u.phone, "message": f"{notification.subject}: "
                                              f"{notification.body}"[:480]},
                   {"Authorization": f"Bearer {settings.SMS_GATEWAY_TOKEN}"})
    elif notification.channel == "telegram":
        _post_json(f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage",
                   {"chat_id": u.telegram_chat_id, "text": f"{notification.subject}\n{notification.body}"})
