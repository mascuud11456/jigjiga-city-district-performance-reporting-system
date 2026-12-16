"""
Hardened Django admin used by the System Administrator for configuration
(users, districts, sectors, indicators, targets, weights, deadlines,
settings, report templates). Requires the 'admin' role and a verified second
factor. Nothing can be deleted from the admin (deactivate instead); submitted
data is read-only here and changes only through the correction workflow.
"""
from django.contrib import admin
from django_otp.admin import OTPAdminSite


class JCAAdminSite(OTPAdminSite):
    site_header = "JCA-DPRS – Maamulka Nidaamka"
    site_title = "JCA-DPRS Admin"
    index_title = "Configuration"

    def has_permission(self, request):
        u = request.user
        return bool(u.is_active and u.is_authenticated and getattr(u, "role", None) == "admin" and u.is_verified())


site = JCAAdminSite(name="jca_admin")


class ConfigAdmin(admin.ModelAdmin):
    """Full edit rights for the admin role, never delete."""

    def has_module_permission(self, request):
        return site.has_permission(request)

    def has_view_permission(self, request, obj=None):
        return site.has_permission(request)

    def has_add_permission(self, request, obj=None):
        return site.has_permission(request)

    def has_change_permission(self, request, obj=None):
        return site.has_permission(request)

    def has_delete_permission(self, request, obj=None):
        return False

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)
        return actions

    def save_model(self, request, obj, form, change):
        from apps.audit.service import log_event

        super().save_model(request, obj, form, change)
        log_event("CONFIG_CHANGED" if change else "CONFIG_CREATED", request=request, obj=obj,
                  details={"fields": list(form.changed_data)})


class ReadOnlyAdmin(ConfigAdmin):
    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False
