from django.conf import settings
from django.db import models


class FormType(models.TextChoices):
    DAILY = "DAILY", "Daily"
    WEEKLY = "WEEKLY", "Weekly"
    MONTHLY = "MONTHLY", "Monthly"


class SubmissionStatus(models.TextChoices):
    SUBMITTED = "SUBMITTED", "Submitted (locked)"
    SUPERSEDED = "SUPERSEDED", "Superseded by an approved correction"


class Submission(models.Model):
    """
    One locked submission of one form by one district for one reporting slot.
    Immutable once written (DB trigger); corrections create a new version.
    """

    district = models.ForeignKey("catalog.District", on_delete=models.PROTECT, related_name="submissions")
    form_type = models.CharField(max_length=8, choices=FormType.choices)
    report_date = models.DateField()
    slot_key = models.CharField(max_length=16)  # D2026-12-16 | W2026-51 | EM2019-04
    version = models.PositiveSmallIntegerField(default=1)
    is_current = models.BooleanField(default=True)
    status = models.CharField(max_length=10, choices=SubmissionStatus.choices, default=SubmissionStatus.SUBMITTED)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    submitted_at = models.DateTimeField()
    deadline_at = models.DateTimeField()
    is_late = models.BooleanField(default=False)
    receipt_no = models.CharField(max_length=32, unique=True)
    content_hash = models.CharField(max_length=64)
    comments = models.TextField(blank=True)
    challenges = models.TextField(blank=True)
    # Structured parts of the daily report: {"remarks": {row: text}, "incidents": [...], "prepared_by": name}
    details = models.JSONField(default=dict, blank=True)
    client_uuid = models.UUIDField(null=True, blank=True, unique=True)  # idempotent offline sync
    previous = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    superseded_at = models.DateTimeField(null=True, blank=True)
    required_expected = models.PositiveSmallIntegerField(default=0)
    required_filled = models.PositiveSmallIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["district", "form_type", "slot_key"], condition=models.Q(is_current=True),
                                    name="one_current_submission_per_slot"),
        ]
        indexes = [models.Index(fields=["district", "report_date"]), models.Index(fields=["report_date"])]
        ordering = ["-report_date", "district__number"]


class SubmissionValue(models.Model):
    """
    One indicator value. Stored in a table partitioned by year of report_date
    (see migration 0002). district/report_date are denormalised for RLS and
    partition pruning.
    """

    id = models.BigAutoField(primary_key=True)
    submission = models.ForeignKey(Submission, on_delete=models.PROTECT, related_name="values")
    indicator = models.ForeignKey("catalog.Indicator", on_delete=models.PROTECT, related_name="+")
    district = models.ForeignKey("catalog.District", on_delete=models.PROTECT, related_name="+")
    report_date = models.DateField()
    value = models.DecimalField(max_digits=18, decimal_places=4, null=True)
    is_outlier = models.BooleanField(default=False)

    class Meta:
        db_table = "submission_value"
        managed = True


class Attachment(models.Model):
    district = models.ForeignKey("catalog.District", on_delete=models.PROTECT, related_name="+")
    submission = models.ForeignKey(Submission, on_delete=models.PROTECT, related_name="attachments")
    original_name = models.CharField(max_length=200)
    content_type = models.CharField(max_length=64)
    size_bytes = models.PositiveIntegerField()
    original_size_bytes = models.PositiveIntegerField()
    storage_key = models.CharField(max_length=200, unique=True)
    sha256 = models.CharField(max_length=64)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    uploaded_at = models.DateTimeField(auto_now_add=True)


class CorrectionStatus(models.TextChoices):
    REQUESTED = "REQUESTED", "Requested by officer"
    REOPENED = "REOPENED", "Reopened by administrator"
    PENDING_APPROVAL = "PENDING_APPROVAL", "Corrected values awaiting Mayor"
    APPROVED = "APPROVED", "Approved – new version saved"
    REJECTED = "REJECTED", "Rejected"


class CorrectionRequest(models.Model):
    submission = models.ForeignKey(Submission, on_delete=models.PROTECT, related_name="corrections")
    district = models.ForeignKey("catalog.District", on_delete=models.PROTECT, related_name="+")
    status = models.CharField(max_length=16, choices=CorrectionStatus.choices, default=CorrectionStatus.REQUESTED)
    reason = models.TextField()
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    requested_at = models.DateTimeField(auto_now_add=True)
    reopened_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+")
    reopened_at = models.DateTimeField(null=True)
    proposed_values = models.JSONField(default=dict, blank=True)  # {indicator_id: "value"}
    proposed_comments = models.TextField(blank=True)
    proposed_challenges = models.TextField(blank=True)
    proposed_details = models.JSONField(null=True, blank=True)  # None = keep the original's details
    proposed_at = models.DateTimeField(null=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+")
    decided_at = models.DateTimeField(null=True)
    decision_note = models.TextField(blank=True)
    new_submission = models.ForeignKey(Submission, null=True, on_delete=models.PROTECT, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["submission"], name="one_open_correction",
                condition=models.Q(status__in=["REQUESTED", "REOPENED", "PENDING_APPROVAL"]),
            )
        ]
        ordering = ["-requested_at"]


class DeletionStatus(models.TextChoices):
    PENDING = "PENDING", "Pending Mayor approval"
    APPROVED = "APPROVED", "Approved and executed"
    REJECTED = "REJECTED", "Rejected"


class DeletionRequest(models.Model):
    """Two-person rule: an Administrator requests, the Mayor approves, then the system deletes."""

    object_type = models.CharField(max_length=32)  # "submission" | "attachment"
    object_id = models.BigIntegerField()
    reason = models.TextField()
    status = models.CharField(max_length=10, choices=DeletionStatus.choices, default=DeletionStatus.PENDING)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    requested_at = models.DateTimeField(auto_now_add=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+")
    decided_at = models.DateTimeField(null=True)
    snapshot = models.JSONField(default=dict)  # copy of what was deleted (kept forever)
