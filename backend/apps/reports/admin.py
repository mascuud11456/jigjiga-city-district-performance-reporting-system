from apps.common.admin_site import ConfigAdmin, site

from .models import ReportTemplate


class ReportTemplateAdmin(ConfigAdmin):
    list_display = ("language", "classification", "updated_at")


site.register(ReportTemplate, ReportTemplateAdmin)
