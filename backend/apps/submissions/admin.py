from apps.common.admin_site import ReadOnlyAdmin, site

from .models import CorrectionRequest, Submission


class SubmissionAdmin(ReadOnlyAdmin):
    list_display = ("receipt_no", "district", "form_type", "report_date", "version", "is_current", "is_late",
                    "submitted_at")
    list_filter = ("district", "form_type", "is_late", "is_current")
    search_fields = ("receipt_no",)


class CorrectionAdmin(ReadOnlyAdmin):
    list_display = ("id", "submission", "district", "status", "requested_at", "decided_at")
    list_filter = ("status", "district")


site.register(Submission, SubmissionAdmin)
site.register(CorrectionRequest, CorrectionAdmin)
