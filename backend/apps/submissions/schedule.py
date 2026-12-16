"""
Reporting slots and deadlines.

  DAILY    one slot per working day; deadline = that day at the daily deadline (EAT)
  WEEKLY   one slot per ISO week; due on the configured weekday (default Friday)
  MONTHLY  one slot per month in the default calendar (Ethiopian by default);
           due on the month's last day
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from apps.catalog.models import Frequency, Indicator, SystemSettings
from apps.common import periods as P

EAT = ZoneInfo("Africa/Addis_Ababa")


@dataclass(frozen=True)
class Slot:
    form_type: str
    key: str
    due_date: date
    deadline: datetime


def deadline_on(d: date, cfg: SystemSettings) -> datetime:
    return datetime.combine(d, cfg.daily_deadline, tzinfo=EAT)


def slot_for(form_type: str, report_date: date, cfg: SystemSettings) -> Slot:
    if form_type == Frequency.DAILY:
        return Slot(form_type, P.period_for(report_date, P.DAY).key, report_date, deadline_on(report_date, cfg))
    if form_type == Frequency.WEEKLY:
        week = P.period_for(report_date, P.WEEK)
        due = week.start + timedelta(days=cfg.weekly_due_weekday)
        return Slot(form_type, week.key, due, deadline_on(due, cfg))
    if form_type == Frequency.MONTHLY:
        month = P.period_for(report_date, P.MONTH, cfg.default_calendar)
        return Slot(form_type, month.key, month.end, deadline_on(month.end, cfg))
    raise ValueError("Unknown form type")


def is_working_day(d: date, cfg: SystemSettings) -> bool:
    return d.weekday() in (cfg.working_weekdays or []) and d.isoformat() not in (cfg.holidays or [])


def active_form_types():
    return set(Indicator.objects.filter(is_active=True, sector__is_active=True)
               .values_list("frequency", flat=True).distinct())


def expected_slots(period: P.Period, cfg: SystemSettings, now=None, form_types=None):
    """
    Slots that a district is expected to have submitted within `period`:
    every slot whose due date falls inside the period and whose deadline has
    already passed. (Slots not yet due are added by the caller if submitted.)
    """
    now = now or timezone.now()
    form_types = active_form_types() if form_types is None else form_types
    seen, slots = set(), []
    for d in P.iter_days(period.start, period.end):
        for ft in (Frequency.DAILY, Frequency.WEEKLY, Frequency.MONTHLY):
            if ft not in form_types:
                continue
            if ft == Frequency.DAILY and not is_working_day(d, cfg):
                continue
            s = slot_for(ft, d, cfg)
            if s.key in seen and s.form_type == ft:
                continue
            if period.contains(s.due_date) and s.deadline <= now:
                seen.add(s.key)
                slots.append(s)
    return slots
