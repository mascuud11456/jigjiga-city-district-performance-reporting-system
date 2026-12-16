"""
Builds the frozen data snapshot of a report. Every format (PDF/DOCX/PPTX)
renders from this snapshot, so all formats agree and the SHA-256 of the
snapshot is what the QR authenticity check verifies.
"""
import hashlib
import json
import secrets
from collections import defaultdict
from datetime import date
from decimal import Decimal

from django.db import connection
from django.utils import timezone

from apps.analytics import scoring
from apps.analytics.views import band_color, get_evaluations, sector_comparison
from apps.catalog.models import District, Sector, SystemSettings
from apps.common import periods as P
from apps.common.dbctx import system_context
from apps.common.ethcal import to_ethiopian
from apps.common.i18n import t
from apps.submissions.models import Submission

from .models import Report, ReportKind, ReportTemplate

KIND_PERIOD = {ReportKind.DAILY: P.DAY, ReportKind.WEEKLY: P.WEEK, ReportKind.MONTHLY: P.MONTH,
               ReportKind.QUARTERLY: P.QUARTER, ReportKind.YEARLY: P.YEAR}
KIND_CODE = {"DAILY": "DAY", "WEEKLY": "WK", "MONTHLY": "MON", "QUARTERLY": "QTR", "YEARLY": "ANN",
             "DISTRICT": "DST", "COMPARISON": "CMP"}
RECOMMENDATION_THRESHOLD = Decimal("60")


class ReportError(ValueError):
    pass


def _s(x):
    return None if x is None else str(x)


def fmt_num(x):
    """Human-readable number for report tables: thousands separators, at most 2 decimals."""
    if x is None:
        return None
    v = Decimal(str(x))
    if v == v.to_integral_value():
        return f"{int(v):,}"
    return f"{v.quantize(Decimal('0.01')):,}".rstrip("0").rstrip(".")


def _dates(d: date, lang):
    return {"gregorian": d.isoformat(), "ethiopian": to_ethiopian(d).format(lang),
            "ethiopian_iso": to_ethiopian(d).iso()}


def next_ref_no(kind, period: P.Period):
    efy = P.efy_of(period.start)
    with connection.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(%s)", [77_001])
    prefix = f"JCA/DPRS/{efy}/{KIND_CODE[kind]}/"
    last = Report.objects.filter(ref_no__startswith=prefix).order_by("-ref_no").values_list("ref_no", flat=True).first()
    seq = int(last.rsplit("/", 1)[1]) + 1 if last else 1
    return f"{prefix}{seq:04d}"


def build_snapshot(kind, period: P.Period, lang="so", district_id=None, district_ids=None):
    if kind in KIND_PERIOD and period.type != KIND_PERIOD[kind]:
        raise ReportError(f"A {kind} report needs a {KIND_PERIOD[kind]} period")
    cfg = SystemSettings.load()
    tpl = ReportTemplate.objects.filter(language=lang).first()
    with system_context():
        evals = get_evaluations(period)
        if kind == ReportKind.DISTRICT:
            if not district_id:
                raise ReportError("A district report needs a district")
            evals_focus = [e for e in evals if e.district_id == int(district_id)]
        elif kind == ReportKind.COMPARISON and district_ids:
            ids = {int(i) for i in district_ids}
            evals_focus = [e for e in evals if e.district_id in ids]
        else:
            evals_focus = evals
        subs = list(Submission.objects.filter(is_current=True, report_date__gte=period.start,
                                              report_date__lte=period.end,
                                              district_id__in=[e.district_id for e in evals_focus])
                    .exclude(challenges="", comments="").order_by("report_date"))
        trend_periods = [period]
        n_trend = 7 if period.type == P.DAY else 6
        for _ in range(n_trend - 1):
            trend_periods.insert(0, P.previous(trend_periods[0]))
        trend = []
        for tp in trend_periods:
            if tp.start > timezone.localdate():
                continue
            tev = {e.district_id: e.composite for e in get_evaluations(tp)}
            trend.append({"label": tp.label(lang), "key": tp.key, "values": {str(k): _s(v) for k, v in tev.items()}})
        sectors_cmp = sector_comparison(evals_focus)
    sectors = {s.id: s for s in Sector.objects.all()}
    districts = {d.id: d for d in District.objects.all()}

    def dname(did):
        return districts[did].name(lang)

    ranking = [{
        "rank": e.rank, "district_id": e.district_id, "district": dname(e.district_id),
        "performance": _s(e.performance), "timeliness": _s(e.timeliness), "completeness": _s(e.completeness),
        "composite": _s(e.composite), "band": e.band, "band_label": t(f"band.{e.band}", lang),
        "color": band_color(e.band, cfg), "change": e.rank_change,
        "composite_change": _s(e.composite - e.previous_composite) if e.previous_composite is not None else None,
    } for e in evals_focus]

    challenges = defaultdict(list)
    for s in subs:
        text = "; ".join(x for x in (s.challenges.strip(), s.comments.strip()) if x)
        if text:
            challenges[s.district_id].append({"date": s.report_date.isoformat(), "text": text[:600]})

    district_blocks = []
    for e in evals_focus:
        per_sector = defaultdict(list)
        for row in e.details.get("indicators", []):
            per_sector[row["sector_id"]].append({
                "name": row["name"].get(lang) or row["name"]["so"], "unit": row["unit"],
                "target": fmt_num(row["target"]), "actual": fmt_num(row["actual"]),
                "achievement": row["achievement"],
            })
        sector_list = []
        for sid in sorted(per_sector, key=lambda i: (sectors[i].order, sectors[i].code)):
            rows = per_sector[sid]
            sector_list.append({"name": sectors[sid].name(lang), "indicators": rows,
                                "achievement": _s(next((r["districts"].get(str(e.district_id))
                                                       for r in sectors_cmp if r["sector"]["id"] == sid), None))})
        district_blocks.append({
            "district_id": e.district_id, "name": dname(e.district_id), "rank": e.rank,
            "composite": _s(e.composite), "performance": _s(e.performance), "timeliness": _s(e.timeliness),
            "completeness": _s(e.completeness), "band": e.band, "band_label": t(f"band.{e.band}", lang),
            "color": band_color(e.band, cfg), "sectors": sector_list,
            "challenges": challenges.get(e.district_id, [])[-15:],
        })

    # --- executive summary ---------------------------------------------------
    summary = [t("sum.intro", lang, n=len(evals_focus), period=period.label(lang))]
    if evals_focus:
        avg = scoring.q2(sum((e.composite for e in evals_focus), Decimal(0)) / len(evals_focus))
        avg_t = scoring.q2(sum((e.timeliness for e in evals_focus), Decimal(0)) / len(evals_focus))
        avg_c = scoring.q2(sum((e.completeness for e in evals_focus), Decimal(0)) / len(evals_focus))
        summary.append(t("sum.average", lang, avg=avg, band=t(f"band.{scoring.band(avg, cfg.bands)}", lang)))
        best, worst = evals_focus[0], evals_focus[-1]
        summary.append(t("sum.best", lang, name=dname(best.district_id), score=best.composite))
        if len(evals_focus) > 1:
            summary.append(t("sum.worst", lang, name=dname(worst.district_id), score=worst.composite))
        summary.append(t("sum.timeliness", lang, t=avg_t, c=avg_c))
        below = [e for e in evals_focus if e.composite < cfg.low_score_threshold]
        if below:
            summary.append(t("sum.below", lang, k=len(below), th=cfg.low_score_threshold))

    # --- recommendations (< 60%) ----------------------------------------------
    recs = []
    for e in evals_focus:
        if e.composite < RECOMMENDATION_THRESHOLD:
            recs.append(t("rec.district", lang, name=dname(e.district_id), score=e.composite))
        if e.timeliness < RECOMMENDATION_THRESHOLD:
            recs.append(t("rec.timeliness", lang, name=dname(e.district_id), t=e.timeliness))
        low_inds = sorted((r for r in e.details.get("indicators", [])
                           if r["achievement"] is not None and Decimal(r["achievement"]) < RECOMMENDATION_THRESHOLD),
                          key=lambda r: Decimal(r["achievement"]))[:8]
        for r in low_inds:
            recs.append(t("rec.indicator", lang, name=dname(e.district_id),
                          indicator=r["name"].get(lang) or r["name"]["so"], ach=r["achievement"]))
    if not recs:
        recs.append(t("rec.none", lang, th=RECOMMENDATION_THRESHOLD))

    now = timezone.localtime()
    title_kind = t(f"kind.{kind}", lang)
    return {
        "kind": kind, "language": lang,
        "title": f"{title_kind} – {t('report.title_suffix', lang)}",
        "period": {"key": period.key, "type": period.type, "label": period.label(lang),
                   "start": _dates(period.start, lang), "end": _dates(period.end, lang)},
        "issued": _dates(now.date(), lang), "generated_at": now.isoformat(timespec="seconds"),
        "office": {"name": cfg.office_name(lang), "sub": cfg.sub_office(lang),
                   "lines": [ln for ln in (tpl.header_lines.splitlines() if tpl else []) if ln.strip()]},
        "classification": tpl.classification if tpl else "SIR / CONFIDENTIAL",
        "signature_titles": {
            "prepared": (tpl.prepared_by_title if tpl and tpl.prepared_by_title else t("field.prepared_by", lang)),
            "checked": (tpl.checked_by_title if tpl and tpl.checked_by_title else t("field.checked_by", lang)),
            "approved": (tpl.approved_by_title if tpl and tpl.approved_by_title else t("field.approved_by", lang)),
        },
        "footer_note": tpl.footer_note if tpl else "",
        "extra_css": tpl.extra_css if tpl else "",
        "district_focus": dname(int(district_id)) if district_id else None,
        "ranking": ranking, "districts": district_blocks, "summary": summary, "recommendations": recs,
        "trend": trend, "district_names": {str(i): d.name(lang) for i, d in districts.items()},
        "sector_comparison": [{"sector": sectors[r["sector"]["id"]].name(lang),
                               "values": {k: _s(v) for k, v in r["districts"].items()}} for r in sectors_cmp],
        "bands": cfg.bands,
    }


def snapshot_hash(data) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                          .encode()).hexdigest()


def create_report(user, kind, period: P.Period, lang="so", district_id=None, district_ids=None):
    data = build_snapshot(kind, period, lang, district_id, district_ids)
    ref = next_ref_no(kind, period)
    data["ref_no"] = ref
    return Report.objects.create(ref_no=ref, kind=kind, period_key=period.key, district_id=district_id,
                                 language=lang, data=data, content_hash=snapshot_hash(data),
                                 verify_token=secrets.token_urlsafe(18)[:24], created_by=user)
