"""
Roll-ups per district and indicator.

  DAY      from raw current submission values
  WEEK     from DAY aggregates
  MONTH    from DAY aggregates (Gregorian and Ethiopian months)
  QUARTER  from MONTH aggregates (calendar quarters / EFY quarters)
  YEAR     from QUARTER aggregates (calendar year / Ethiopian fiscal year)

Each aggregate keeps sum, count, max and last so the next level is exact for
every aggregation type (SUM, AVG, LAST, MAX). Higher levels never need the
raw rows, so raw data can be archived after 2 years without losing summaries.
"""
from collections import defaultdict
from datetime import date
from decimal import Decimal

from django.db import transaction
from django.db.models import Count, Max, Sum

from apps.catalog.models import Aggregation, Indicator
from apps.common import periods as P
from apps.common.dbctx import system_context
from apps.submissions.models import SubmissionValue

from .models import Aggregate

_UPDATE_FIELDS = ["period_type", "calendar", "start_date", "end_date", "value", "sum_value", "count", "max_value",
                  "last_value", "last_date"]


def final_value(agg_type, s, c, mx, last):
    if c == 0:
        return None
    if agg_type == Aggregation.SUM:
        return s
    if agg_type == Aggregation.AVG:
        return (Decimal(s) / c).quantize(Decimal("0.0001"))
    if agg_type == Aggregation.MAX:
        return mx
    return last


def _upsert(rows):
    if rows:
        Aggregate.objects.bulk_create(rows, update_conflicts=True,
                                      unique_fields=["district", "indicator", "period_key"],
                                      update_fields=_UPDATE_FIELDS, batch_size=1000)


def _aggregate_days(start: date, end: date, agg_types):
    raw = (SubmissionValue.objects
           .filter(report_date__gte=start, report_date__lte=end, submission__is_current=True, value__isnull=False)
           .values("district_id", "indicator_id", "report_date")
           .annotate(s=Sum("value"), c=Count("id"), mx=Max("value")))
    # LAST within a day: only one current value per slot normally; use the max id.
    lasts = {}
    for row in (SubmissionValue.objects
                .filter(report_date__gte=start, report_date__lte=end, submission__is_current=True,
                        value__isnull=False)
                .order_by("district_id", "indicator_id", "report_date", "id")
                .values_list("district_id", "indicator_id", "report_date", "value")):
        lasts[row[:3]] = row[3]
    Aggregate.objects.filter(period_type=P.DAY, start_date__gte=start, start_date__lte=end).delete()
    rows = []
    for r in raw:
        k = (r["district_id"], r["indicator_id"], r["report_date"])
        d = r["report_date"]
        rows.append(Aggregate(
            district_id=k[0], indicator_id=k[1], period_type=P.DAY, calendar=P.GC, period_key=f"D{d.isoformat()}",
            start_date=d, end_date=d, sum_value=r["s"], count=r["c"], max_value=r["mx"], last_value=lasts[k],
            last_date=d, value=final_value(agg_types[k[1]], r["s"], r["c"], r["mx"], lasts[k]),
        ))
    _upsert(rows)


def _combine(period: P.Period, child_type: str, child_calendar: str, agg_types):
    children = Aggregate.objects.filter(period_type=child_type, start_date__gte=period.start,
                                        end_date__lte=period.end)
    if child_type != P.DAY:
        children = children.filter(calendar=child_calendar)
    acc = defaultdict(lambda: {"s": Decimal(0), "c": 0, "mx": None, "last": None, "ld": None})
    for a in children.only("district_id", "indicator_id", "sum_value", "count", "max_value", "last_value",
                           "last_date"):
        x = acc[(a.district_id, a.indicator_id)]
        x["s"] += a.sum_value
        x["c"] += a.count
        if a.max_value is not None and (x["mx"] is None or a.max_value > x["mx"]):
            x["mx"] = a.max_value
        if a.last_date is not None and (x["ld"] is None or a.last_date >= x["ld"]):
            x["ld"], x["last"] = a.last_date, a.last_value
    rows = [Aggregate(district_id=d, indicator_id=i, period_type=period.type, calendar=period.calendar,
                      period_key=period.key, start_date=period.start, end_date=period.end, sum_value=x["s"],
                      count=x["c"], max_value=x["mx"], last_value=x["last"], last_date=x["ld"],
                      value=final_value(agg_types[i], x["s"], x["c"], x["mx"], x["last"]))
            for (d, i), x in acc.items()]
    stale = Aggregate.objects.filter(period_key=period.key)
    keep = {(r.district_id, r.indicator_id) for r in rows}
    for a in stale.only("id", "district_id", "indicator_id"):
        if (a.district_id, a.indicator_id) not in keep:
            a.delete()
    _upsert(rows)


def affected_periods(start: date, end: date):
    """All WEEK/MONTH/QUARTER/YEAR periods (both calendars) touching [start, end], in roll-up order."""
    out = {t: {} for t in (P.WEEK, P.MONTH, P.QUARTER, P.YEAR)}
    for d in P.iter_days(start, end):
        out[P.WEEK].setdefault(P.period_for(d, P.WEEK).key, P.period_for(d, P.WEEK))
        for cal in P.CALENDARS:
            for t in (P.MONTH, P.QUARTER, P.YEAR):
                p = P.period_for(d, t, cal)
                out[t].setdefault(p.key, p)
    return out


@transaction.atomic
def run_aggregation(start: date, end: date):
    """Recompute aggregates for every period touching [start, end]."""
    with system_context():
        agg_types = dict(Indicator.objects.values_list("id", "aggregation"))
        _aggregate_days(start, end, agg_types)
        ap = affected_periods(start, end)
        for p in ap[P.WEEK].values():
            _combine(p, P.DAY, P.GC, agg_types)
        for p in ap[P.MONTH].values():
            _combine(p, P.DAY, P.GC, agg_types)
        for p in ap[P.QUARTER].values():
            _combine(p, P.MONTH, p.calendar, agg_types)
        for p in ap[P.YEAR].values():
            _combine(p, P.QUARTER, p.calendar, agg_types)
