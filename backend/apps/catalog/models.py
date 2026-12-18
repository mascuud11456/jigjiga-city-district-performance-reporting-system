from datetime import time
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models


class Lang3(models.Model):
    name_so = models.CharField("Magaca (Soomaali)", max_length=200)
    name_am = models.CharField("ስም (አማርኛ)", max_length=200, blank=True)
    name_en = models.CharField("Name (English)", max_length=200, blank=True)

    class Meta:
        abstract = True

    def name(self, lang="so"):
        return getattr(self, f"name_{lang}", "") or self.name_so

    def __str__(self):
        return self.name_so


class District(Lang3):
    number = models.PositiveSmallIntegerField(unique=True)  # D{n} in receipt numbers
    code = models.CharField(max_length=16, unique=True)
    is_active = models.BooleanField(default=True)
    attachment_quota_mb = models.PositiveIntegerField(default=500)

    class Meta:
        ordering = ["number"]


class SectorLayout(models.TextChoices):
    LIST = "LIST", "Plain list of indicators"
    TARGET_TOTAL = "TARGET_TOTAL", "Table: target, actual, variance, %, with a total row"
    TARGET_REMARKS = "TARGET_REMARKS", "Table: target, actual, remarks"
    MATRIX = "MATRIX", "Grid: rows x columns (see layout_meta), with remarks and a total row"


class Sector(Lang3):
    code = models.CharField(max_length=32, unique=True)
    order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    layout = models.CharField(max_length=16, choices=SectorLayout.choices, default=SectorLayout.LIST)
    # MATRIX: {"rows": [{"code", "so", "am", "en"}], "columns": [{"code", "so", "am", "en"}]}
    layout_meta = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["order", "code"]


class Direction(models.TextChoices):
    HIGHER = "HIGHER", "Higher is better"
    LOWER = "LOWER", "Lower is better"


class Aggregation(models.TextChoices):
    SUM = "SUM", "Sum"
    AVG = "AVG", "Average"
    LAST = "LAST", "Last value"
    MAX = "MAX", "Maximum"


class Frequency(models.TextChoices):
    DAILY = "DAILY", "Daily"
    WEEKLY = "WEEKLY", "Weekly"
    MONTHLY = "MONTHLY", "Monthly"


class Indicator(Lang3):
    sector = models.ForeignKey(Sector, on_delete=models.PROTECT, related_name="indicators")
    code = models.CharField(max_length=32, unique=True)
    unit = models.CharField(max_length=32)
    direction = models.CharField(max_length=6, choices=Direction.choices, default=Direction.HIGHER)
    aggregation = models.CharField(max_length=4, choices=Aggregation.choices, default=Aggregation.SUM)
    weight = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("1.00"))
    frequency = models.CharField(max_length=7, choices=Frequency.choices, default=Frequency.DAILY)
    required = models.BooleanField(default=True)
    min_value = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    max_value = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    order = models.PositiveSmallIntegerField(default=0)
    layout_row = models.CharField(max_length=32, blank=True)  # MATRIX sectors: row code
    layout_col = models.CharField(max_length=32, blank=True)  # MATRIX sectors: column code

    class Meta:
        ordering = ["sector__order", "order", "code"]

    def clean(self):
        if self.weight is not None and self.weight <= 0:
            raise ValidationError({"weight": "Weight must be positive."})
        if self.min_value is not None and self.max_value is not None and self.min_value > self.max_value:
            raise ValidationError({"max_value": "max_value must be >= min_value."})


class Target(models.Model):
    """Target per district, indicator and period (e.g. EM2019-04, EQ2019-2, EFY2019, GM2026-12)."""

    indicator = models.ForeignKey(Indicator, on_delete=models.PROTECT, related_name="targets")
    district = models.ForeignKey(District, on_delete=models.PROTECT, related_name="targets")
    period_type = models.CharField(max_length=8)
    period_key = models.CharField(max_length=16)
    value = models.DecimalField(max_digits=18, decimal_places=4)
    # True: `value` is a target per working day (the "Daily Target" of the paper form); the
    # target of any period is then value x working days. False: `value` is for the whole period.
    per_day = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["indicator", "district", "period_key"], name="uniq_target")]
        indexes = [models.Index(fields=["district", "period_key"])]

    def clean(self):
        from apps.common.periods import parse_key

        try:
            p = parse_key(self.period_key)
        except ValueError as exc:
            raise ValidationError({"period_key": str(exc)}) from exc
        self.period_type = p.type


def default_weekdays():
    return [0, 1, 2, 3, 4]  # Mon-Fri


def default_bands():
    return [
        {"min": 90, "code": "EXCELLENT", "color": "#1B7F3B"},
        {"min": 75, "code": "GOOD", "color": "#7CB342"},
        {"min": 60, "code": "SATISFACTORY", "color": "#F9A825"},
        {"min": 50, "code": "LOW", "color": "#EF6C00"},
        {"min": 0, "code": "VERY_LOW", "color": "#C62828"},
    ]


class SystemSettings(models.Model):
    """Singleton (pk=1) editable by the System Administrator."""

    office_name_so = models.CharField(max_length=200, default="Maamulka Magaalada Jigjiga")
    office_name_am = models.CharField(max_length=200, default="የጅግጅጋ ከተማ አስተዳደር")
    office_name_en = models.CharField(max_length=200, default="Jigjiga City Administration")
    sub_office_so = models.CharField(max_length=200, default="Xafiiska Duqa Magaalada")
    sub_office_am = models.CharField(max_length=200, default="የከንቲባ ጽሕፈት ቤት")
    sub_office_en = models.CharField(max_length=200, default="Office of the Mayor")
    logo_key = models.CharField(max_length=200, blank=True)  # object key in storage
    daily_deadline = models.TimeField(default=time(18, 0))  # EAT
    weekly_due_weekday = models.PositiveSmallIntegerField(default=4)  # Friday
    working_weekdays = models.JSONField(default=default_weekdays)
    default_calendar = models.CharField(max_length=2, default="EC")
    backfill_days = models.PositiveSmallIntegerField(default=7)
    outlier_multiplier = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("3.00"))
    achievement_cap = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("120.00"))
    weight_performance = models.DecimalField(max_digits=4, decimal_places=2, default=Decimal("0.70"))
    weight_timeliness = models.DecimalField(max_digits=4, decimal_places=2, default=Decimal("0.15"))
    weight_completeness = models.DecimalField(max_digits=4, decimal_places=2, default=Decimal("0.15"))
    low_score_threshold = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("60.00"))
    bands = models.JSONField(default=default_bands)
    holidays = models.JSONField(default=list, blank=True)  # ISO dates without expected submissions

    class Meta:
        verbose_name_plural = "System settings"

    def clean(self):
        total = self.weight_performance + self.weight_timeliness + self.weight_completeness
        if total != Decimal("1.00"):
            raise ValidationError("Composite weights must sum to 1.00")

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def office_name(self, lang):
        return getattr(self, f"office_name_{lang}", self.office_name_so)

    def sub_office(self, lang):
        return getattr(self, f"sub_office_{lang}", self.sub_office_so)
