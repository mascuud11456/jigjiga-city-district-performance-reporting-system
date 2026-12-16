from collections import defaultdict
from decimal import Decimal

from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsLeadership, IsVerifiedUser
from apps.audit.service import log_event
from apps.catalog.models import District, Indicator, Sector, SystemSettings
from apps.common import periods as P
from apps.common.dbctx import system_context
from apps.submissions.models import CorrectionRequest, Submission, SubmissionValue
from apps.submissions.schedule import EAT, is_working_day, slot_for

from . import scoring
from .aggregation import run_aggregation
from .evaluation import evaluate_period
from .models import Aggregate, Evaluation


def _today():
    return timezone.now().astimezone(EAT).date()


def resolve_period(request, default_type=P.MONTH):
    cfg = SystemSettings.load()
    key = request.query_params.get("period")
    if key:
        return P.parse_key(key)
    cal = request.query_params.get("calendar") or cfg.default_calendar
    return P.period_for(_today(), request.query_params.get("type", default_type), cal)


def get_evaluations(period, refresh=False):
    qs = Evaluation.objects.filter(period_key=period.key).select_related("district")
    if refresh or not qs.exists():
        run_aggregation(period.start, min(period.end, _today()))
        evaluate_period(period)
        qs = Evaluation.objects.filter(period_key=period.key).select_related("district")
    return sorted(qs, key=lambda e: (e.rank, e.district.number))


def band_color(code, cfg):
    return next((b.get("color") for b in cfg.bands if b["code"] == code), "#777777")


def district_name(d):
    return {"so": d.name_so, "am": d.name_am, "en": d.name_en}


def ranking_rows(evals, cfg):
    return [{
        "rank": e.rank, "previous_rank": e.previous_rank, "rank_change": e.rank_change,
        "district": {"id": e.district.id, "number": e.district.number, "code": e.district.code,
                     "name": district_name(e.district)},
        "performance": e.performance, "timeliness": e.timeliness, "completeness": e.completeness,
        "composite": e.composite, "previous_composite": e.previous_composite,
        "composite_change": (e.composite - e.previous_composite) if e.previous_composite is not None else None,
        "band": e.band, "color": band_color(e.band, cfg),
    } for e in evals]


def today_status(cfg, now=None):
    now = now or timezone.now()
    today = now.astimezone(EAT).date()
    slot = slot_for("DAILY", today, cfg)
    subs = {s.district_id: s for s in Submission.objects.filter(form_type="DAILY", slot_key=slot.key,
                                                                is_current=True)}
    working = is_working_day(today, cfg)
    out = []
    for d in District.objects.filter(is_active=True):
        s = subs.get(d.id)
        if s:
            st = "late" if s.is_late else "submitted"
        elif not working:
            st = "not_expected"
        else:
            st = "missing" if now > slot.deadline else "pending"
        out.append({"district": {"id": d.id, "code": d.code, "number": d.number, "name": district_name(d)},
                    "status": st, "receipt_no": s.receipt_no if s else None,
                    "submitted_at": s.submitted_at if s else None})
    return {"date": today, "deadline": slot.deadline, "working_day": working, "districts": out}


def sector_comparison(evals, lang_names=True):
    sectors = {s.id: s for s in Sector.objects.all()}
    table = defaultdict(lambda: defaultdict(list))
    for e in evals:
        for row in e.details.get("indicators", []):
            if row["achievement"] is not None:
                table[row["sector_id"]][e.district_id].append((Decimal(row["weight"]), Decimal(row["achievement"])))
    out = []
    for sid, per_d in table.items():
        s = sectors.get(sid)
        out.append({"sector": {"id": sid, "code": s.code if s else "", "name": district_name(s) if s else {}},
                    "districts": {str(did): scoring.q2(scoring.performance(items)) for did, items in per_d.items()}})
    return sorted(out, key=lambda x: x["sector"]["code"])


def trend(period, n=6):
    """Composite per district for the last n periods of the same type (oldest first)."""
    ps = [period]
    for _ in range(n - 1):
        ps.insert(0, P.previous(ps[0]))
    series = []
    for p in ps:
        evals = Evaluation.objects.filter(period_key=p.key)
        if not evals.exists() and p.start <= _today():
            evaluate_period(p)
            evals = Evaluation.objects.filter(period_key=p.key)
        series.append({"period": p.key, "label": p.label(), "values": {str(e.district_id): e.composite
                                                                       for e in evals}})
    return series


class DashboardView(APIView):
    permission_classes = [IsLeadership]

    def get(self, request):
        cfg = SystemSettings.load()
        try:
            period = resolve_period(request)
        except ValueError:
            return Response({"detail": "Invalid period"}, status=400)
        refresh = request.query_params.get("refresh") == "1"
        with system_context():
            evals = get_evaluations(period, refresh=refresh)
            district_filter = request.query_params.get("district")
            sector_filter = request.query_params.get("sector")
            ranking = ranking_rows(evals, cfg)
            sectors = sector_comparison(evals)
            if sector_filter:
                sectors = [s for s in sectors if str(s["sector"]["id"]) == sector_filter]
            trend_data = trend(period, int(request.query_params.get("n", 6)))
            today = today_status(cfg)
            open_corrections = CorrectionRequest.objects.filter(
                status__in=["REQUESTED", "REOPENED", "PENDING_APPROVAL"]).count()
            outliers_today = SubmissionValue.objects.filter(report_date=today["date"], is_outlier=True,
                                                            submission__is_current=True).count()
        if district_filter:
            ranking_view = [r for r in ranking if str(r["district"]["id"]) == district_filter]
        else:
            ranking_view = ranking
        n = len(evals) or 1
        avg = lambda f: scoring.q2(sum((getattr(e, f) for e in evals), Decimal(0)) / n)  # noqa: E731
        low = [r for r in ranking if r["composite"] < cfg.low_score_threshold]
        alerts = []
        for r in low:
            alerts.append({"level": "danger", "type": "low_score", "district": r["district"],
                           "value": r["composite"]})
        for d in today["districts"]:
            if d["status"] in ("missing", "late"):
                alerts.append({"level": "warning", "type": d["status"], "district": d["district"]})
        if open_corrections:
            alerts.append({"level": "info", "type": "open_corrections", "value": open_corrections})
        if outliers_today:
            alerts.append({"level": "info", "type": "outliers_today", "value": outliers_today})
        log_event("DASHBOARD_VIEW", request=request, details={"period": period.key})
        return Response({
            "period": {"key": period.key, "type": period.type, "calendar": period.calendar,
                       "start": period.start, "end": period.end, "label": period.label(request.user.language)},
            "kpis": {
                "avg_composite": avg("composite"), "avg_performance": avg("performance"),
                "avg_timeliness": avg("timeliness"), "avg_completeness": avg("completeness"),
                "avg_band": scoring.band(avg("composite"), cfg.bands),
                "districts": len(evals), "below_threshold": len(low),
                "submitted_today": sum(1 for d in today["districts"] if d["status"] in ("submitted", "late")),
                "best": ranking[0]["district"] if ranking else None,
            },
            "today": today, "ranking": ranking_view, "sectors": sectors, "trend": trend_data, "alerts": alerts,
            "bands": cfg.bands,
        })


class DrilldownView(APIView):
    """district -> sector -> indicator -> daily entries."""

    permission_classes = [IsLeadership]

    def get(self, request):
        q = request.query_params
        try:
            period = resolve_period(request)
            district = District.objects.get(pk=int(q["district"]))
        except (KeyError, ValueError, District.DoesNotExist):
            return Response({"detail": "district and a valid period are required"}, status=400)
        with system_context():
            ev = next((e for e in get_evaluations(period) if e.district_id == district.id), None)
            rows = ev.details.get("indicators", []) if ev else []
            out = {"period": period.key, "district": {"id": district.id, "name": district_name(district)}}
            if q.get("indicator"):
                ind = Indicator.objects.get(pk=int(q["indicator"]))
                vals = (SubmissionValue.objects.filter(district=district, indicator=ind,
                                                       report_date__gte=period.start, report_date__lte=period.end,
                                                       submission__is_current=True)
                        .select_related("submission").order_by("report_date"))
                out["indicator"] = next((r for r in rows if r["indicator_id"] == ind.id), None)
                out["entries"] = [{"date": v.report_date, "value": v.value, "is_outlier": v.is_outlier,
                                   "receipt_no": v.submission.receipt_no, "submission_id": v.submission_id,
                                   "is_late": v.submission.is_late} for v in vals]
            elif q.get("sector"):
                out["indicators"] = [r for r in rows if str(r["sector_id"]) == q["sector"]]
            else:
                per = defaultdict(list)
                for r in rows:
                    per[r["sector_id"]].append(r)
                out["sectors"] = []
                for s in Sector.objects.filter(id__in=per.keys()):
                    items = [(Decimal(r["weight"]), Decimal(r["achievement"]) if r["achievement"] else None)
                             for r in per[s.id]]
                    out["sectors"].append({"id": s.id, "code": s.code, "name": district_name(s),
                                           "achievement": scoring.q2(scoring.performance(items)),
                                           "indicators": len(per[s.id])})
                if ev:
                    out["scores"] = {"performance": ev.performance, "timeliness": ev.timeliness,
                                     "completeness": ev.completeness, "composite": ev.composite, "band": ev.band,
                                     "rank": ev.rank}
        log_event("DRILLDOWN_VIEW", request=request, district_id=district.id, details=dict(q.items()))
        return Response(out)


class IndicatorTrendView(APIView):
    permission_classes = [IsLeadership]

    def get(self, request):
        q = request.query_params
        cfg = SystemSettings.load()
        ptype, cal = q.get("type", P.MONTH), q.get("calendar", cfg.default_calendar)
        try:
            n = min(int(q.get("n", 12)), 36)
            p = P.period_for(_today(), ptype, cal)
        except ValueError:
            return Response({"detail": "Invalid parameters"}, status=400)
        keys = [p]
        for _ in range(n - 1):
            keys.insert(0, P.previous(keys[0]))
        with system_context():
            aggs = Aggregate.objects.filter(period_key__in=[k.key for k in keys])
            if q.get("indicator"):
                aggs = aggs.filter(indicator_id=q["indicator"])
            if q.get("district"):
                aggs = aggs.filter(district_id=q["district"])
            data = defaultdict(dict)
            for a in aggs:
                data[a.period_key][str(a.district_id)] = a.value
        return Response([{"period": k.key, "label": k.label(request.user.language), "values": data.get(k.key, {})}
                         for k in keys])


class RecomputeView(APIView):
    permission_classes = [IsLeadership]

    def post(self, request):
        try:
            period = P.parse_key(str(request.data.get("period", "")))
        except ValueError:
            return Response({"detail": "Invalid period"}, status=400)
        with system_context():
            evals = get_evaluations(period, refresh=True)
        log_event("EVALUATION_RECOMPUTED", request=request, details={"period": period.key})
        return Response(ranking_rows(evals, SystemSettings.load()))


class PeriodsView(APIView):
    permission_classes = [IsVerifiedUser]

    def get(self, request):
        cfg = SystemSettings.load()
        ptype = request.query_params.get("type", P.MONTH)
        cal = request.query_params.get("calendar", cfg.default_calendar)
        try:
            n = min(int(request.query_params.get("n", 12)), 60)
            p = P.period_for(_today(), ptype, cal)
        except ValueError:
            return Response({"detail": "Invalid parameters"}, status=400)
        out = []
        for _ in range(n):
            out.append({"key": p.key, "label": p.label(request.user.language), "start": p.start, "end": p.end})
            p = P.previous(p)
        return Response(out)


class CatalogView(APIView):
    permission_classes = [IsLeadership]

    def get(self, request):
        return Response({
            "districts": [{"id": d.id, "number": d.number, "code": d.code, "name": district_name(d)}
                          for d in District.objects.filter(is_active=True)],
            "sectors": [{"id": s.id, "code": s.code, "name": district_name(s)} for s in Sector.objects.all()],
            "indicators": [{"id": i.id, "code": i.code, "sector_id": i.sector_id, "name": district_name(i),
                            "unit": i.unit, "frequency": i.frequency, "aggregation": i.aggregation,
                            "direction": i.direction, "weight": i.weight, "required": i.required}
                           for i in Indicator.objects.filter(is_active=True)],
        })
