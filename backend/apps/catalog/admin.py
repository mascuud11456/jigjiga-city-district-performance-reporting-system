from apps.common.admin_site import ConfigAdmin, site

from .models import District, Indicator, Sector, SystemSettings, Target


class DistrictAdmin(ConfigAdmin):
    list_display = ("number", "code", "name_so", "name_am", "name_en", "attachment_quota_mb", "is_active")


class SectorAdmin(ConfigAdmin):
    list_display = ("order", "code", "name_so", "name_en", "is_active")


class IndicatorAdmin(ConfigAdmin):
    list_display = ("code", "name_so", "sector", "unit", "direction", "aggregation", "weight", "frequency",
                    "required", "is_active")
    list_filter = ("sector", "frequency", "direction", "aggregation", "required", "is_active")
    search_fields = ("code", "name_so", "name_en", "name_am")


class TargetAdmin(ConfigAdmin):
    list_display = ("indicator", "district", "period_key", "period_type", "value")
    list_filter = ("district", "period_type", "indicator__sector")
    search_fields = ("indicator__code", "period_key")
    readonly_fields = ("period_type",)


class SettingsAdmin(ConfigAdmin):
    def has_add_permission(self, request, obj=None):
        return site.has_permission(request) and not SystemSettings.objects.exists()


site.register(District, DistrictAdmin)
site.register(Sector, SectorAdmin)
site.register(Indicator, IndicatorAdmin)
site.register(Target, TargetAdmin)
site.register(SystemSettings, SettingsAdmin)
