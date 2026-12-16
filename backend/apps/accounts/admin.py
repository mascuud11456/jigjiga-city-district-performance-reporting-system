from django import forms
from django.contrib import messages
from django.contrib.auth import password_validation
from django_otp.plugins.otp_totp.models import TOTPDevice

from apps.audit.service import log_event
from apps.common.admin_site import ConfigAdmin, site

from .models import User


class UserForm(forms.ModelForm):
    new_password = forms.CharField(required=False, widget=forms.PasswordInput,
                                   help_text="Set an initial/new password (min 12 characters).")

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email", "phone", "telegram_chat_id", "role", "district",
                  "language", "is_active")

    def clean_new_password(self):
        pw = self.cleaned_data.get("new_password")
        if pw:
            password_validation.validate_password(pw, self.instance)
        return pw

    def clean(self):
        data = super().clean()
        if data.get("role") == "officer" and not data.get("district"):
            self.add_error("district", "District data officers must be bound to a district.")
        if data.get("role") != "officer" and data.get("district"):
            self.add_error("district", "Only district data officers have a district.")
        if not self.instance.pk and not data.get("new_password"):
            self.add_error("new_password", "Required for new users.")
        return data


class UserAdmin(ConfigAdmin):
    form = UserForm
    list_display = ("username", "get_full_name", "role", "district", "is_active", "locked_until", "last_login")
    list_filter = ("role", "district", "is_active")
    search_fields = ("username", "first_name", "last_name", "email")
    actions = ["unlock", "reset_mfa"]

    def save_model(self, request, obj, form, change):
        pw = form.cleaned_data.get("new_password")
        if pw:
            obj.set_password(pw)
        super().save_model(request, obj, form, change)

    @staticmethod
    def _audit(request, action, qs):
        for u in qs:
            log_event(action, request=request, obj=u)

    def unlock(self, request, queryset):
        queryset.update(failed_login_count=0, locked_until=None)
        self._audit(request, "ACCOUNT_UNLOCKED", queryset)
        messages.success(request, "Unlocked.")

    def reset_mfa(self, request, queryset):
        TOTPDevice.objects.filter(user__in=queryset).delete()
        self._audit(request, "MFA_RESET", queryset)
        messages.success(request, "Authenticator reset; the user enrols again at next login.")


site.register(User, UserAdmin)
