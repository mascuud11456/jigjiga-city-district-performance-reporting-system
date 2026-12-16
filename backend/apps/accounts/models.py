from datetime import timedelta

from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models
from django.utils import timezone

MAX_FAILED_LOGINS = 5
LOCKOUT_MINUTES = 15


class Role(models.TextChoices):
    MAYOR = "mayor", "Mayor"
    DEPUTY_MAYOR = "deputy_mayor", "Deputy Mayor"
    ADMIN = "admin", "System Administrator"
    OFFICER = "officer", "District Data Officer"


LEADERSHIP = {Role.MAYOR, Role.DEPUTY_MAYOR, Role.ADMIN}
STRICT_MFA_ROLES = {Role.MAYOR, Role.DEPUTY_MAYOR, Role.ADMIN}  # TOTP only


class User(AbstractUser):
    role = models.CharField(max_length=20, choices=Role.choices)
    # Officers are bound to exactly one district; the district is never taken from user input.
    district = models.ForeignKey("catalog.District", null=True, blank=True, on_delete=models.PROTECT,
                                 related_name="officers")
    phone = models.CharField(max_length=20, blank=True)
    telegram_chat_id = models.CharField(max_length=32, blank=True)
    language = models.CharField(max_length=2, choices=[("so", "Soomaali"), ("am", "አማርኛ"), ("en", "English")],
                                default="so")
    failed_login_count = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    password_changed_at = models.DateTimeField(null=True, blank=True)
    # Deputy Mayor may approve only while delegated by the Mayor.
    approval_delegated_until = models.DateTimeField(null=True, blank=True)
    approval_delegated_by = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL,
                                              related_name="+")

    objects = UserManager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                name="officer_has_district",
                condition=(models.Q(role="officer", district__isnull=False)
                           | (~models.Q(role="officer") & models.Q(district__isnull=True))),
            )
        ]

    # --- role helpers -----------------------------------------------------
    @property
    def is_officer(self):
        return self.role == Role.OFFICER

    @property
    def is_leadership(self):
        return self.role in LEADERSHIP

    def can_approve(self, now=None):
        now = now or timezone.now()
        if self.role == Role.MAYOR:
            return True
        return bool(self.role == Role.DEPUTY_MAYOR and self.approval_delegated_until
                    and self.approval_delegated_until > now)

    # --- lockout ----------------------------------------------------------
    def is_locked(self, now=None):
        now = now or timezone.now()
        return bool(self.locked_until and self.locked_until > now)

    def register_failed_login(self, now=None):
        now = now or timezone.now()
        if self.locked_until and self.locked_until <= now:
            self.failed_login_count = 0
            self.locked_until = None
        self.failed_login_count += 1
        if self.failed_login_count >= MAX_FAILED_LOGINS:
            self.locked_until = now + timedelta(minutes=LOCKOUT_MINUTES)
        self.save(update_fields=["failed_login_count", "locked_until"])

    def reset_failed_logins(self):
        if self.failed_login_count or self.locked_until:
            self.failed_login_count = 0
            self.locked_until = None
            self.save(update_fields=["failed_login_count", "locked_until"])
