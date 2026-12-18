"""
Load the official daily report (revenue, security, emergencies) as the active catalogue.

  python manage.py load_catalog

Every other sector and indicator is set inactive (never deleted: old submissions keep
their history). Safe to run again: it only updates names and layout.
"""
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.catalog import official
from apps.catalog.models import Indicator, Sector
from apps.common.dbctx import system_context


class Command(BaseCommand):
    help = "Load the official daily report catalogue and deactivate everything else."

    @transaction.atomic
    def handle(self, *args, **opts):
        with system_context():
            sectors = {}
            for code, order, layout, so, am, en in official.SECTORS:
                sectors[code], _ = Sector.objects.update_or_create(code=code, defaults={
                    "order": order, "layout": layout, "name_so": so, "name_am": am, "name_en": en,
                    "is_active": True, "layout_meta": official.matrix_meta() if layout == "MATRIX" else {}})
            codes = []
            for row in official.indicator_rows():
                code = row.pop("code")
                sector = sectors[row.pop("sector")]
                Indicator.objects.update_or_create(code=code, defaults={
                    **row, "sector": sector, "aggregation": "SUM", "frequency": "DAILY", "weight": Decimal("1"),
                    "min_value": Decimal("0"), "is_active": True})
                codes.append(code)
            old_ind = Indicator.objects.exclude(code__in=codes).filter(is_active=True).update(is_active=False)
            old_sec = Sector.objects.exclude(code__in=list(sectors)).filter(is_active=True).update(is_active=False)
        self.stdout.write(self.style.SUCCESS(
            f"Official catalogue loaded: {len(sectors)} sectors, {len(codes)} indicators. "
            f"Set inactive: {old_sec} old sectors, {old_ind} old indicators."))
        self.stdout.write("Next: set the daily targets on the 'Hadafyada' page.")
