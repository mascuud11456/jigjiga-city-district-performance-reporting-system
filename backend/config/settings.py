"""
JCA-DPRS Django settings.

Every secret comes from the environment (or a vault agent that renders
environment variables). Nothing secret is hard-coded here: in production the
process refuses to start when a required secret is missing.
"""
import os
from pathlib import Path

from celery.schedules import crontab

BASE_DIR = Path(__file__).resolve().parent.parent


def env(name, default=None, required=False):
    value = os.environ.get(name, default)
    if required and not value:
        raise RuntimeError(f"Required environment variable {name} is not set")
    return value


def env_bool(name, default=False):
    return str(os.environ.get(name, default)).lower() in {"1", "true", "yes", "on"}


def env_list(name, default=""):
    return [v.strip() for v in os.environ.get(name, default).split(",") if v.strip()]


DEBUG = env_bool("DJANGO_DEBUG", False)
TESTING = env_bool("JCA_TESTING", False)
_dev = DEBUG or TESTING

SECRET_KEY = env("DJANGO_SECRET_KEY", "dev-only-insecure-key-change-me" if _dev else None, required=not _dev)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", "https://localhost")
PUBLIC_BASE_URL = env("JCA_PUBLIC_BASE_URL", "https://localhost")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "django_otp",
    "django_otp.plugins.otp_totp",
    "django_otp.plugins.otp_static",
    "django_otp.plugins.otp_email",
    "apps.common",
    "apps.accounts",
    "apps.audit",
    "apps.catalog",
    "apps.submissions",
    "apps.analytics",
    "apps.reports",
    "apps.notifications",
    "apps.ops",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "apps.common.middleware.SecurityHeadersMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "apps.accounts.middleware.IdleTimeoutMiddleware",
    "apps.accounts.middleware.AdminIPAllowlistMiddleware",
    "apps.common.middleware.DBSecurityContextMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
AUTH_USER_MODEL = "accounts.User"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]

# --- Database -------------------------------------------------------------
# The application connects as a NON-superuser role without BYPASSRLS.
# All data tables use FORCE ROW LEVEL SECURITY, so the policies apply even
# to the table owner.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("POSTGRES_DB", "jca_dprs"),
        "USER": env("POSTGRES_USER", "jca_app"),
        "PASSWORD": env("POSTGRES_PASSWORD", "devpass" if _dev else None, required=not _dev),
        "HOST": env("POSTGRES_HOST", "localhost"),
        "PORT": env("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": int(env("POSTGRES_CONN_MAX_AGE", "60")),
        "ATOMIC_REQUESTS": True,
        "OPTIONS": {"sslmode": env("POSTGRES_SSLMODE", "prefer")},
    }
}
# Separate autocommit connection for the audit log, so that audit entries
# (e.g. a denied request) are committed even when the request rolls back.
DATABASES["audit"] = {**DATABASES["default"], "ATOMIC_REQUESTS": False, "TEST": {"MIRROR": "default"}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Passwords: Argon2id, minimum 12 characters ----------------------------
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",  # argon2id
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Sessions & cookies ---------------------------------------------------
SESSION_ENGINE = "django.contrib.sessions.backends.db"
SESSION_COOKIE_AGE = 15 * 60          # 15 minutes ...
SESSION_SAVE_EVERY_REQUEST = True     # ... of inactivity (sliding window)
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
IDLE_TIMEOUT_SECONDS = 15 * 60
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_SAMESITE = "Strict"
SESSION_COOKIE_NAME = "__Host-jca_session" if not DEBUG else "jca_session"
CSRF_COOKIE_HTTPONLY = True           # token is fetched from /api/auth/csrf/
CSRF_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SAMESITE = "Strict"
CSRF_USE_SESSIONS = True

# --- Transport security ---------------------------------------------------
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", not _dev)
SECURE_HSTS_SECONDS = 63072000 if not _dev else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; img-src 'self' data: blob:; style-src 'self'; script-src 'self'; "
    "font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; "
    "form-action 'self'; object-src 'none'"
)

# --- Admin network restriction (optional) ---------------------------------
ADMIN_IP_ALLOWLIST = env_list("JCA_ADMIN_IP_ALLOWLIST", "")

# --- i18n -----------------------------------------------------------------
LANGUAGE_CODE = "so"
LANGUAGES = [("so", "Soomaali"), ("am", "አማርኛ"), ("en", "English")]
TIME_ZONE = "Africa/Addis_Ababa"  # EAT, UTC+3
USE_I18N = True
LOCALE_PATHS = [BASE_DIR / "locale"]
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# --- DRF ------------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["apps.accounts.permissions.IsVerifiedUser"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": env("JCA_RATE_ANON", "30/min"),
        "user": env("JCA_RATE_USER", "300/min"),
        "login": env("JCA_RATE_LOGIN", "10/min"),
        "upload": env("JCA_RATE_UPLOAD", "30/hour"),
    },
    "EXCEPTION_HANDLER": "apps.common.exceptions.audited_exception_handler",
    "UNAUTHENTICATED_RESPONSE": None,
}

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache" if not TESTING else
        "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": env("REDIS_URL", "redis://localhost:6379/1"),
    }
}

# --- Celery ---------------------------------------------------------------
CELERY_BROKER_URL = env("CELERY_BROKER_URL", "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = None
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_ALWAYS_EAGER = TESTING
CELERY_BEAT_SCHEDULE = {
    "aggregate-recent": {"task": "apps.analytics.tasks.aggregate_recent", "schedule": crontab(minute=10)},
    "evaluate-periods": {"task": "apps.analytics.tasks.evaluate_current_periods", "schedule": crontab(minute=20)},
    "deadline-reminder": {"task": "apps.notifications.tasks.deadline_reminders", "schedule": crontab(minute="0", hour="16,17")},
    "late-missing-alerts": {"task": "apps.notifications.tasks.late_missing_alerts", "schedule": crontab(minute=15, hour=18)},
    "low-score-alerts": {"task": "apps.notifications.tasks.low_score_alerts", "schedule": crontab(minute=30, hour=7)},
    "disk-monitor": {"task": "apps.ops.tasks.disk_monitor", "schedule": crontab(minute="*/15")},
    "nightly-cleanup": {"task": "apps.ops.tasks.nightly_cleanup", "schedule": crontab(minute=30, hour=1)},
    "archive-raw-data": {"task": "apps.ops.tasks.archive_old_raw_data", "schedule": crontab(minute=0, hour=2, day_of_month=1)},
    "ensure-partitions": {"task": "apps.ops.tasks.ensure_partitions", "schedule": crontab(minute=0, hour=3, day_of_month=1)},
    "audit-chain-verify": {"task": "apps.audit.tasks.verify_audit_chain", "schedule": crontab(minute=45, hour=0)},
}

# --- Object storage (MinIO / S3-compatible) -------------------------------
STORAGE_BACKEND = env("JCA_STORAGE_BACKEND", "local")  # local | s3
LOCAL_STORAGE_ROOT = Path(env("JCA_LOCAL_STORAGE_ROOT", str(BASE_DIR / "var" / "storage")))
S3_ENDPOINT_URL = env("S3_ENDPOINT_URL", "http://minio:9000")
S3_ACCESS_KEY = env("S3_ACCESS_KEY", "")
S3_SECRET_KEY = env("S3_SECRET_KEY", "")
S3_REGION = env("S3_REGION", "us-east-1")
S3_BUCKET_ATTACHMENTS = env("S3_BUCKET_ATTACHMENTS", "jca-attachments")
S3_BUCKET_REPORTS = env("S3_BUCKET_REPORTS", "jca-reports")
S3_BUCKET_ARCHIVE = env("S3_BUCKET_ARCHIVE", "jca-archive")

# AES-256-GCM key for attachments and official reports at rest (32 bytes, base64).
FILE_ENCRYPTION_KEY = env(
    "JCA_FILE_ENCRYPTION_KEY",
    "ZGV2LW9ubHktMzItYnl0ZS1rZXktZG8tbm90LXVzZSE=" if _dev else None,
    required=not _dev,
)

# --- Uploads ----------------------------------------------------------------
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024
IMAGE_MAX_DIMENSION = 1600
CLAMAV_ENABLED = env_bool("JCA_CLAMAV_ENABLED", not _dev)
CLAMAV_HOST = env("CLAMAV_HOST", "clamav")
CLAMAV_PORT = int(env("CLAMAV_PORT", "3310"))

# --- Reports ----------------------------------------------------------------
REPORT_CACHE_DAYS = 30
DOWNLOAD_LINK_TTL_SECONDS = 10 * 60
REPORT_FONT_FAMILY = env("JCA_REPORT_FONT", "Noto Sans, Noto Sans Ethiopic, DejaVu Sans, sans-serif")

# --- Storage monitoring ---------------------------------------------------
DISK_MONITOR_PATHS = env_list("JCA_DISK_MONITOR_PATHS", "/")
DISK_ALERT_THRESHOLDS = [70, 85, 95]
LOG_RETENTION_DAYS = 90
RAW_DATA_RETENTION_YEARS = 2

# --- Notifications --------------------------------------------------------
EMAIL_BACKEND = env("DJANGO_EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", "localhost")
EMAIL_PORT = int(env("EMAIL_PORT", "587"))
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "no-reply@localhost")
OTP_EMAIL_SENDER = DEFAULT_FROM_EMAIL
TELEGRAM_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN", "")
SMS_GATEWAY_URL = env("SMS_GATEWAY_URL", "")
SMS_GATEWAY_TOKEN = env("SMS_GATEWAY_TOKEN", "")
OTP_TOTP_ISSUER = "JCA-DPRS"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": env("DJANGO_LOG_LEVEL", "INFO")},
    "loggers": {name: {"level": "WARNING"} for name in ("weasyprint", "fontTools", "matplotlib")},
}
