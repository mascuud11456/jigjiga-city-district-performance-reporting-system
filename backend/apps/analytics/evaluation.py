"""
Per-period evaluation and ranking of districts (spec §4).
"""
from collections import defaultdict
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.catalog.models import Aggregation, District, Frequency, Indicator, SystemSettings, Target
from apps.common import periods as P
from apps.common.dbctx import system_context
from apps.submissions.models import Submission
from apps.submissions.schedule import EAT, expected_slots, is_working_day

from . import scoring
from .models import Aggregate, Evaluation

_PARENT_TYPES = {P.DAY: [P.WEEK, P.MONTH, P.QUARTER, P.YEAR], P.WEEK: [P.MONTH, P.QUARTER, P.YEAR],
                 P.MONTH: [P.QUARTER, P.YEAR], P.QUARTER: [P.YEAR], P.YEAR: []}


def _span_units(period, indicator, cfg, until=None):
    """Units used to pro-rate SUM targets: working days for daily indicators, calendar days otherwise."""
    end = min(period.end, until) if until else period.end
    if end < period.start:
        return 0
    if indicator.frequency == Frequency.DAILY:
        return sum(1 for d in P.iter_days(period.start, end) if is_working_day(d, cfg))
    return (end - period.start).days + 1


def resolve_target(period, indicator, district_id, targets, cfg, today):
    """
    Target for a period: the exact target if set, otherwise derived from the
    smallest enclosing period that has one (SUM targets are pro-rated; AVG,
    LAST and MAX targets apply as-is). For a period still in progress, SUM
    targets are pro-rated to the elapsed part so mid-period scores are fair.

    A per-day target ("Daily Target" on the paper form, stored on an EFY key)
    means value x working days for SUM indicators, and the value itself
    otherwise. If the fiscal year has none, the latest earlier year's applies,
    so daily targets carry forward until leadership changes them.
    `targets` maps (indicator_id, district_id, period_key) -> (value, per_day).
    """
    hit = targets.get((indicator.id, district_id, period.key))
    source = period if hit is not None else None
    if hit is None:
        for ptype in _PARENT_TYPES[period.type]:
            for cal in ([P.GC] if ptype == P.WEEK else [period.calendar, *[c for c in P.CALENDARS
                                                                           if c != period.calendar]]):
                parent = P.period_for(period.start, ptype, cal)
                v = targets.get((indicator.id, district_id, parent.key))
                if v is not None:
                    source, hit = parent, v
                    break
            if hit is not None:
                break
    if hit is None:
        efy = P.efy_of(period.start)
        for year in range(efy - 1, efy - 6, -1):
            v = targets.get((indicator.id, district_id, f"EFY{year}"))
            if v is not None and v[1]:
                source, hit = None, v
                break
    if hit is None:
        return None
    value, per_day = hit
    if indicator.aggregation != Aggregation.SUM:
        return value
    covered = _span_units(period, indicator, cfg, until=today if period.end > today else None)
    if per_day:
        return (Decimal(value) * Decimal(covered)).quantize(Decimal("0.0001"))
    total = _span_units(source, indicator, cfg)
    if total == 0:
        return None
    return (Decimal(value) * Decimal(covered) / Decimal(total)).quantize(Decimal("0.0001"))


def _load_targets(district_ids):
    return {(t.indicator_id, t.district_id, t.period_key): (t.value, t.per_day)
            for t in Target.objects.filter(district_id__in=district_ids)}


def evaluate_district(period, district, indicators, targets, aggregates, cfg, now, submissions):
    today = now.astimezone(EAT).date()
    details, items = [], []
    for ind in indicators:
        actual = aggregates.get((district.id, ind.id))
        target = resolve_target(period, ind, district.id, targets, cfg, today)
        ach = scoring.achievement(actual, target, ind.direction, cfg.achievement_cap)
        items.append((ind.weight, ach))
        details.append({
            "indicator_id": ind.id, "code": ind.code, "sector": ind.sector.code, "sector_id": ind.sector_id,
            "name": {"so": ind.name_so, "am": ind.name_am, "en": ind.name_en}, "unit": ind.unit,
            "weight": str(ind.weight), "direction": ind.direction,
            "target": None if target is None else str(target), "actual": None if actual is None else str(actual),
            "achievement": None if ach is None else str(scoring.q2(ach)),
        })
    perf = scoring.performance(items)

    form_types = {i.frequency for i in indicators}
    required_per_form = defaultdict(int)
    for i in indicators:
        if i.required:
            required_per_form[i.frequency] += 1
    slots = {s.key: s for s in expected_slots(period, cfg, now=now, form_types=form_types)}
    subs = {s.slot_key: s for s in submissions.get(district.id, [])}
    expected_keys = set(slots) | set(subs)
    expected = len(expected_keys)
    on_time = sum(1 for k in expected_keys if k in subs and not subs[k].is_late)
    req_expected = sum(subs[k].required_expected if k in subs else required_per_form[slots[k].form_type]
                       for k in expected_keys)
    req_filled = sum(subs[k].required_filled for k in expected_keys if k in subs)
    timeliness = scoring.ratio_pct(on_time, expected)
    completeness = scoring.ratio_pct(req_filled, req_expected) if req_expected else (
        scoring.D100 if expected and all(k in subs for k in expected_keys) else scoring.D0)
    comp = scoring.composite(perf, timeliness, completeness, cfg.weight_performance, cfg.weight_timeliness,
                             cfg.weight_completeness)
    return {
        "district": district, "performance": scoring.q2(perf), "timeliness": scoring.q2(timeliness),
        "completeness": scoring.q2(completeness), "composite": scoring.q2(comp),
        "band": scoring.band(comp, cfg.bands), "expected": expected, "on_time": on_time, "details": details,
    }


@transaction.atomic
def evaluate_period(period: P.Period, now=None):
    now = now or timezone.now()
    with system_context():
        cfg = SystemSettings.load()
        districts = list(District.objects.filter(is_active=True))
        indicators = list(Indicator.objects.filter(is_active=True, sector__is_active=True).select_related("sector"))
        targets = _load_targets([d.id for d in districts])
        aggregates = {(a.district_id, a.indicator_id): a.value
                      for a in Aggregate.objects.filter(period_key=period.key)}
        submissions = defaultdict(list)
        for s in Submission.objects.filter(is_current=True, report_date__gte=period.start,
                                           report_date__lte=period.end):
            submissions[s.district_id].append(s)
        results = [evaluate_district(period, d, indicators, targets, aggregates, cfg, now, submissions)
                   for d in districts]
        rows = [scoring.Scored(key=r, composite=r["composite"], timeliness=r["timeliness"],
                               completeness=r["completeness"]) for r in results]
        scoring.rank(rows)

        prev = {e.district_id: e for e in Evaluation.objects.filter(period_key=P.previous(period).key)}
        saved = []
        for row in rows:
            r, p = row.key, prev.get(row.key["district"].id)
            ev, _ = Evaluation.objects.update_or_create(
                district=r["district"], period_key=period.key,
                defaults=dict(period_type=period.type, calendar=period.calendar, start_date=period.start,
                              end_date=period.end, performance=r["performance"], timeliness=r["timeliness"],
                              completeness=r["completeness"], composite=r["composite"], band=r["band"],
                              rank=row.rank, previous_rank=p.rank if p else None,
                              previous_composite=p.composite if p else None, expected_submissions=r["expected"],
                              on_time_submissions=r["on_time"], details={"indicators": r["details"]}),
            )
            saved.append(ev)
    return sorted(saved, key=lambda e: (e.rank, e.district.number))
