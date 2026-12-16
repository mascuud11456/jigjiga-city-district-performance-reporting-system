from django.db import models


class Aggregate(models.Model):
    """
    Roll-up of one indicator for one district over one period. sum/count/max/
    last are kept so higher periods can be rolled up exactly from lower ones
    (daily -> weekly, daily -> monthly -> quarterly -> yearly) even after raw
    daily rows are archived.
    """

    district = models.ForeignKey("catalog.District", on_delete=models.PROTECT, related_name="+")
    indicator = models.ForeignKey("catalog.Indicator", on_delete=models.PROTECT, related_name="+")
    period_type = models.CharField(max_length=8)
    calendar = models.CharField(max_length=2)
    period_key = models.CharField(max_length=16)
    start_date = models.DateField()
    end_date = models.DateField()
    value = models.DecimalField(max_digits=20, decimal_places=4, null=True)
    sum_value = models.DecimalField(max_digits=22, decimal_places=4, default=0)
    count = models.PositiveIntegerField(default=0)
    max_value = models.DecimalField(max_digits=20, decimal_places=4, null=True)
    last_value = models.DecimalField(max_digits=20, decimal_places=4, null=True)
    last_date = models.DateField(null=True)
    computed_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["district", "indicator", "period_key"], name="uniq_aggregate")]
        indexes = [models.Index(fields=["period_key", "district"]), models.Index(fields=["period_type", "start_date"])]


class Evaluation(models.Model):
    district = models.ForeignKey("catalog.District", on_delete=models.PROTECT, related_name="+")
    period_type = models.CharField(max_length=8)
    calendar = models.CharField(max_length=2)
    period_key = models.CharField(max_length=16)
    start_date = models.DateField()
    end_date = models.DateField()
    performance = models.DecimalField(max_digits=6, decimal_places=2)
    timeliness = models.DecimalField(max_digits=6, decimal_places=2)
    completeness = models.DecimalField(max_digits=6, decimal_places=2)
    composite = models.DecimalField(max_digits=6, decimal_places=2)
    band = models.CharField(max_length=16)
    rank = models.PositiveSmallIntegerField()
    previous_rank = models.PositiveSmallIntegerField(null=True)
    previous_composite = models.DecimalField(max_digits=6, decimal_places=2, null=True)
    expected_submissions = models.PositiveIntegerField(default=0)
    on_time_submissions = models.PositiveIntegerField(default=0)
    details = models.JSONField(default=dict)  # per-indicator target/actual/achievement
    computed_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["district", "period_key"], name="uniq_evaluation")]
        ordering = ["period_key", "rank"]

    @property
    def rank_change(self):
        return None if self.previous_rank is None else self.previous_rank - self.rank
