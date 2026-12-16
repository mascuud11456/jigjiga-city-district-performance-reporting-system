from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from apps.catalog.models import SystemSettings
from apps.common import periods as P
from apps.submissions.schedule import EAT

from .aggregation import run_aggregation
from .evaluation import evaluate_period


@shared_task
def aggregate_recent(days=None):
    today = timezone.now().astimezone(EAT).date()
    days = days or SystemSettings.load().backfill_days + 2
    run_aggregation(today - timedelta(days=days), today)
    return True


@shared_task
def evaluate_current_periods():
    today = timezone.now().astimezone(EAT).date()
    done = []
    for ptype in P.PERIOD_TYPES:
        for cal in ([P.GC] if ptype in (P.DAY, P.WEEK) else P.CALENDARS):
            current = P.period_for(today, ptype, cal)
            for p in (P.previous(current), current):
                evaluate_period(p)
                done.append(p.key)
    return done
