from django.conf import settings
from django.db import models


class ReportKind(models.TextChoices):
    DAILY = "DAILY", "Daily"
    WEEKLY = "WEEKLY", "Weekly"
    MONTHLY = "MONTHLY", "Monthly"
    QUARTERLY = "QUARTERLY", "Quarterly"
    YEARLY = "YEARLY", "Yearly"
    DISTRICT = "DISTRICT", "Single district"
    COMPARISON = "COMPARISON", "District comparison"


ALLOWED_FORMATS = {
    "DAILY": {"pdf"},
    "WEEKLY": {"pdf"},
    "MONTHLY": {"pdf", "docx", "pptx"},
    "QUARTERLY": {"pdf", "docx", "pptx"},
    "YEARLY": {"pdf", "docx", "pptx"},
    "DISTRICT": {"pdf", "docx", "pptx"},
    "COMPARISON": {"pdf", "docx", "pptx"},
}


class ReportTemplate(models.Model):
    """Admin-editable texts/layout overrides. One row per language."""

    language = models.CharField(max_length=2, unique=True)
    classification = models.CharField(max_length=60, default="SIR / CONFIDENTIAL")
    header_lines = models.TextField(blank=True, help_text="Extra header lines, one per line")
    prepared_by_title = models.CharField(max_length=120, blank=True)
    checked_by_title = models.CharField(max_length=120, blank=True)
    approved_by_title = models.CharField(max_length=120, blank=True)
    footer_note = models.CharField(max_length=200, blank=True)
    extra_css = models.TextField(blank=True, help_text="Additional CSS for the PDF layout")
    updated_at = models.DateTimeField(auto_now=True)


class ReportStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    APPROVED = "APPROVED", "Approved (official)"


class Report(models.Model):
    ref_no = models.CharField(max_length=40, unique=True)
    kind = models.CharField(max_length=10, choices=ReportKind.choices)
    period_key = models.CharField(max_length=16)
    district = models.ForeignKey("catalog.District", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    language = models.CharField(max_length=2, default="so")
    data = models.JSONField()          # frozen snapshot that every rendering uses
    content_hash = models.CharField(max_length=64)  # SHA-256 of data, shown via QR verification
    verify_token = models.CharField(max_length=32, unique=True)
    status = models.CharField(max_length=10, choices=ReportStatus.choices, default=ReportStatus.DRAFT)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name="+")
    approved_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["-created_at"]


class ReportFile(models.Model):
    report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name="files")
    fmt = models.CharField(max_length=4)
    storage_key = models.CharField(max_length=200, unique=True)
    size_bytes = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    generated_for = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    generated_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True)  # NULL = official, kept permanently
    is_official = models.BooleanField(default=False)
