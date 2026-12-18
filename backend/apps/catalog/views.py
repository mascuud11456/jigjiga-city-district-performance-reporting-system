"""
Daily targets ("Hadafka maalinlaha") per district and indicator.

Leadership (Mayor, Deputy Mayor, System Administrator) sets one figure per
working day for each district and indicator; it is stored on the Ethiopian
fiscal year (EFY) and carries forward to later years until changed. Weekly,
monthly, quarterly and yearly targets follow from it (value x working days).
Officers only see their own district's targets on the report form.
"""
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsLeadership
from apps.audit.service import log_event
from apps.common import periods as P
from apps.submissions.schedule import EAT

from .models import District, Frequency, Indicator, SectorLayout, Target

TARGET_LAYOUTS = (SectorLayout.TARGET_TOTAL, SectorLayout.TARGET_REMARKS)


def _indicators():
    return list(Indicator.objects.filter(is_active=True, sector__is_active=True, frequency=Frequency.DAILY,
                                         sector__layout__in=TARGET_LAYOUTS).select_related("sector"))


def _year(request):
    current = P.efy_of(timezone.now().astimezone(EAT).date())
    raw = request.query_params.get("year") if request.method == "GET" else request.data.get("year")
    try:
        year = int(raw) if raw not in (None, "") else current
    except (TypeError, ValueError):
        year = current
    return max(current - 5, min(current + 1, year)), current


class TargetView(APIView):
    permission_classes = [IsLeadership]

    def get(self, request):
        year, current = _year(request)
        indicators = _indicators()
        districts = list(District.objects.filter(is_active=True))
        stored = {}
        for t in Target.objects.filter(period_key=f"EFY{year}", per_day=True, indicator__in=indicators):
            stored.setdefault(str(t.district_id), {})[str(t.indicator_id)] = f"{t.value.normalize():f}"
        # Years without their own figures use the latest earlier year's (shown so the screen is not empty).
        inherited = {}
        for t in (Target.objects.filter(per_day=True, indicator__in=indicators, period_key__startswith="EFY")
                  .order_by("period_key")):
            try:
                y = int(t.period_key[3:])
            except ValueError:
                continue
            if y < year:
                inherited.setdefault(str(t.district_id), {})[str(t.indicator_id)] = f"{t.value.normalize():f}"
        return Response({
            "year": year, "current_year": current, "years": list(range(current - 1, current + 2)),
            "districts": [{"id": d.id, "number": d.number,
                           "name": {"so": d.name_so, "am": d.name_am, "en": d.name_en}} for d in districts],
            "sectors": [{"code": code, "name": {"so": s.name_so, "am": s.name_am, "en": s.name_en},
                         "indicators": [{"id": i.id, "code": i.code, "unit": i.unit,
                                         "name": {"so": i.name_so, "am": i.name_am, "en": i.name_en}}
                                        for i in indicators if i.sector.code == code]}
                        for code, s in {i.sector.code: i.sector for i in indicators}.items()],
            "values": stored, "inherited": inherited,
        })

    @transaction.atomic
    def post(self, request):
        year, _ = _year(request)
        indicators = {i.id: i for i in _indicators()}
        districts = set(District.objects.filter(is_active=True).values_list("id", flat=True))
        rows = request.data.get("values")
        if not isinstance(rows, list) or len(rows) > 2000:
            return Response({"detail": "Invalid values"}, status=400)
        errors, changes = {}, []
        for row in rows:
            try:
                d, i = int(row.get("district")), int(row.get("indicator"))
            except (TypeError, ValueError, AttributeError):
                return Response({"detail": "Invalid values"}, status=400)
            if d not in districts or i not in indicators:
                return Response({"detail": "Invalid values"}, status=400)
            raw = row.get("value")
            if raw is None or str(raw).strip() == "":
                changes.append((d, i, None))
                continue
            try:
                value = Decimal(str(raw).strip().replace(",", ""))
            except InvalidOperation:
                errors[f"{d}:{i}"] = "invalid_number"
                continue
            if not value.is_finite() or value < 0 or value >= Decimal("1e12"):
                errors[f"{d}:{i}"] = "out_of_range"
                continue
            changes.append((d, i, value.quantize(Decimal("0.0001"))))
        if errors:
            return Response({"detail": "Validation failed", "errors": errors}, status=400)
        key = f"EFY{year}"
        saved = removed = 0
        for d, i, value in changes:
            if value is None:
                removed += Target.objects.filter(district_id=d, indicator_id=i, period_key=key).delete()[0]
            else:
                Target.objects.update_or_create(district_id=d, indicator_id=i, period_key=key,
                                                defaults={"period_type": P.YEAR, "value": value, "per_day": True})
                saved += 1
        from apps.analytics.tasks import evaluate_current_periods

        transaction.on_commit(evaluate_current_periods.delay)  # scores reflect the new targets right away
        log_event("TARGETS_UPDATED", request=request, object_type="Target", object_id=key,
                  details={"year": key, "saved": saved, "removed": removed})
        return Response({"saved": saved, "removed": removed, "year": year})
