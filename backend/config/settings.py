"""Django settings for the AGENDA SaaS API."""
import logging
import os
from pathlib import Path

from corsheaders.defaults import default_headers
from datetime import timedelta

BASE_DIR = Path(__file__).resolve().parent.parent
REDIS_URL = os.getenv("REDIS_URL", "").strip()
if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "agenda-local-throttle",
        }
    }
if os.getenv("DJANGO_TESTING") == "true":
    CACHES = {
        "default": {"BACKEND": "django.core.cache.backends.dummy.DummyCache"}
    }
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "local-development-only-change-me")
DEBUG = os.getenv("DJANGO_DEBUG", "true").lower() == "true"
ALLOWED_HOSTS = [host for host in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if host]
RENDER_EXTERNAL_HOSTNAME = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip()
if RENDER_EXTERNAL_HOSTNAME and RENDER_EXTERNAL_HOSTNAME not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)
ADMIN_PATH = os.getenv("DJANGO_ADMIN_PATH", "admin").strip("/") or "admin"
CSRF_TRUSTED_ORIGINS = [
    origin for origin in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if origin
]
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
DATA_UPLOAD_MAX_NUMBER_FIELDS = 1000
TRUST_PROXY_HEADERS = os.getenv("DJANGO_TRUST_PROXY_HEADERS", "false").lower() == "true"
TRUSTED_PROXY_COUNT = max(int(os.getenv("DJANGO_TRUSTED_PROXY_COUNT", "1")), 0)

INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "rest_framework", "rest_framework_simplejwt", "drf_spectacular", "apps.identity", "apps.tenancy", "apps.audit",
    "rest_framework_simplejwt.token_blacklist",
    "apps.customers", "apps.catalog", "apps.workforce",
    "apps.notifications", "apps.bookings", "apps.inventory", "apps.sales", "apps.reports",
    "apps.billing",
    "apps.mobile",
    "apps.legal",
    "corsheaders",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware", "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware", "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.audit.middleware.SecurityEventsMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "DIRS": [BASE_DIR / "templates"], "APP_DIRS": True,
              "OPTIONS": {"context_processors": ["django.template.context_processors.request", "django.contrib.auth.context_processors.auth",
              "django.contrib.messages.context_processors.messages"]}}]
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

if os.getenv("AGENDA_USE_POSTGRES") == "true" and os.getenv("DATABASE_URL"):
    import dj_database_url
    DATABASES = {"default": dj_database_url.parse(os.environ["DATABASE_URL"], conn_max_age=600, ssl_require=not DEBUG)}
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}

AUTH_USER_MODEL = "identity.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
     "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
PASSWORD_RESET_TIMEOUT = 60 * 60
EMAIL_VERIFICATION_TIMEOUT = 60 * 60 * 48
AGENDA_WEB_BASE_URL = os.getenv("AGENDA_WEB_BASE_URL", "http://127.0.0.1:5173").rstrip("/")
BILLING_GATEWAY = os.getenv("BILLING_GATEWAY", "fake").strip().lower()
MERCADOPAGO_ACCESS_TOKEN = os.getenv("MERCADOPAGO_ACCESS_TOKEN", "").strip()
MERCADOPAGO_PUBLIC_KEY = os.getenv("MERCADOPAGO_PUBLIC_KEY", "").strip()
MERCADOPAGO_WEBHOOK_SECRET = os.getenv("MERCADOPAGO_WEBHOOK_SECRET", "").strip()
MERCADOPAGO_MODE = os.getenv("MERCADOPAGO_MODE", "sandbox").strip().lower()
BILLING_RECONCILE_TOKEN = os.getenv("BILLING_RECONCILE_TOKEN", "").strip()
BILLING_RECONCILE_INTERVAL_MINUTES = int(
    os.getenv("BILLING_RECONCILE_INTERVAL_MINUTES", "15")
)
BILLING_FAKE_BASE_URL = os.getenv(
    "BILLING_FAKE_BASE_URL", "http://127.0.0.1:8000"
).strip().rstrip("/")
EMAIL_BACKEND = os.getenv("DJANGO_EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "no-reply@agenda.local")
EMAIL_ALLOW_DISABLED = os.getenv("DJANGO_EMAIL_ALLOW_DISABLED", "false").lower() == "true"
EMAIL_DELIVERY_DISABLED = EMAIL_BACKEND == "django.core.mail.backends.locmem.EmailBackend"
EMAIL_HOST = os.getenv("DJANGO_EMAIL_HOST", "")
EMAIL_PORT = int(os.getenv("DJANGO_EMAIL_PORT", "587"))
EMAIL_USE_TLS = os.getenv("DJANGO_EMAIL_USE_TLS", "true").lower() == "true"
EMAIL_USE_SSL = os.getenv("DJANGO_EMAIL_USE_SSL", "false").lower() == "true"
EMAIL_HOST_USER = os.getenv("DJANGO_EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("DJANGO_EMAIL_HOST_PASSWORD", "")
EMAIL_TIMEOUT = int(os.getenv("DJANGO_EMAIL_TIMEOUT", "10"))
MOBILE_PUSH_PROVIDER = os.getenv("AGENDA_PUSH_PROVIDER", "console")
MOBILE_PUSH_WEBHOOK_URL = os.getenv("AGENDA_PUSH_WEBHOOK_URL", "")
MOBILE_PUSH_TOKEN = os.getenv("AGENDA_PUSH_TOKEN", "")
WHATSAPP_ENABLED = os.getenv("AGENDA_WHATSAPP_ENABLED", "false").lower() == "true"
WHATSAPP_PROVIDER = os.getenv("AGENDA_WHATSAPP_PROVIDER", "none").strip().lower()
WHATSAPP_ACCESS_TOKEN = os.getenv("AGENDA_WHATSAPP_ACCESS_TOKEN", "").strip()
WHATSAPP_PHONE_NUMBER_ID = os.getenv("AGENDA_WHATSAPP_PHONE_NUMBER_ID", "").strip()
WHATSAPP_REMINDER_TEMPLATE = os.getenv("AGENDA_WHATSAPP_REMINDER_TEMPLATE", "").strip()
WHATSAPP_TEMPLATE_LANGUAGE = os.getenv("AGENDA_WHATSAPP_TEMPLATE_LANGUAGE", "es").strip()
CORS_ALLOW_ALL_ORIGINS = DEBUG
CORS_ALLOWED_ORIGINS = [
    origin for origin in os.getenv("DJANGO_CORS_ORIGINS", "").split(",") if origin
]
CORS_ALLOW_HEADERS = (*default_headers, "x-tenant-context")
LANGUAGE_CODE = "es-cl"
TIME_ZONE = "America/Santiago"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
PRIVATE_MEDIA_ROOT = Path(
    os.environ.get("AGENDA_PRIVATE_MEDIA_ROOT", BASE_DIR / "private-media")
)
if os.getenv("DJANGO_TESTING") == "true":
    PRIVATE_MEDIA_ROOT = Path(
        os.environ.get("AGENDA_TEST_PRIVATE_MEDIA_ROOT", BASE_DIR / "private-media-test")
    )
PUBLIC_BASE_URL = os.getenv("AGENDA_PUBLIC_BASE_URL", "http://localhost:8000").rstrip("/")
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Celery (opcional en desarrollo; obligatorio en producción con múltiples workers)
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", REDIS_URL or "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", CELERY_BROKER_URL)
CELERY_TASK_ALWAYS_EAGER = os.getenv("CELERY_TASK_ALWAYS_EAGER", "false").lower() == "true"
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = TIME_ZONE

CELERY_BEAT_SCHEDULE = {
    "send-booking-reminders-every-hour": {
        "task": "apps.notifications.tasks.send_booking_reminders",
        "schedule": 3600.0,  # cada hora
        "options": {"queue": "default"},
    },
}

SPECTACULAR_SETTINGS = {
    "TITLE": "AGENDA SaaS API",
    "DESCRIPTION": "API multiempresa de agendamiento, inventario y gestión comercial.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {},
    "SCHEMA_PATH_PREFIX": r"/api/v1/",
}

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.tenancy.authentication.TenantJWTAuthentication", "apps.identity.authentication.RevocableJWTAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
    "DEFAULT_FILTER_BACKENDS": ["rest_framework.filters.SearchFilter", "rest_framework.filters.OrderingFilter"],
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.AnonRateThrottle", "rest_framework.throttling.UserRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {"anon": "120/minute", "user": "300/minute", "login": "5/minute", "password_reset": "3/hour", "password_reset_confirm": "10/hour", "registration": "5/hour", "email_verification": "10/hour", "resend_verification": "3/hour", "public": "30/minute", "password_change": "10/hour", "mercadopago_webhook": "30/minute", "billing_reconcile": "5/minute"},
    "NUM_PROXIES": int(os.getenv("DJANGO_NUM_PROXIES", "0")) or None,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}
BOOKING_SLOT_STEP_MINUTES = 15
PUBLIC_RESCHEDULE_CUTOFF_HOURS = int(os.getenv("AGENDA_RESCHEDULE_CUTOFF_HOURS", "2"))
SIMPLE_JWT = {"ACCESS_TOKEN_LIFETIME": timedelta(minutes=15), "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
              "ROTATE_REFRESH_TOKENS": True, "BLACKLIST_AFTER_ROTATION": True,
              "CHECK_USER_IS_ACTIVE": True, "UPDATE_LAST_LOGIN": True}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "%(asctime)s %(levelname)s %(name)s %(module)s %(process)d %(thread)d %(message)s",
        },
        "security": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "verbose"},
    },
    "loggers": {
        "agenda.security": {"handlers": ["console"], "level": "INFO", "propagate": False},
        "django.security": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        "django.request": {"handlers": ["console"], "level": "WARNING", "propagate": True},
        "agenda": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}

if not DEBUG:
    if EMAIL_BACKEND == "django.core.mail.backends.console.EmailBackend":
        raise RuntimeError("Configura un backend de correo real antes de activar producción.")
    if EMAIL_DELIVERY_DISABLED and not EMAIL_ALLOW_DISABLED:
        raise RuntimeError(
            "El correo está deshabilitado. Configura SMTP o habilita temporalmente "
            "DJANGO_EMAIL_ALLOW_DISABLED=true."
        )
    if EMAIL_ALLOW_DISABLED and not EMAIL_DELIVERY_DISABLED:
        raise RuntimeError(
            "DJANGO_EMAIL_ALLOW_DISABLED=true requiere el backend locmem."
        )
    if EMAIL_BACKEND == "django.core.mail.backends.smtp.EmailBackend":
        if not EMAIL_HOST or not EMAIL_HOST_USER or not EMAIL_HOST_PASSWORD:
            raise RuntimeError("Configura host y credenciales SMTP antes de activar producción.")
        if EMAIL_USE_TLS and EMAIL_USE_SSL:
            raise RuntimeError("SMTP no puede usar TLS y SSL simultáneamente.")
    if not EMAIL_DELIVERY_DISABLED and DEFAULT_FROM_EMAIL.endswith("@agenda.local"):
        raise RuntimeError("Configura DEFAULT_FROM_EMAIL con un remitente verificado.")
    if EMAIL_DELIVERY_DISABLED:
        logging.getLogger("agenda").warning(
            "email_delivery_disabled: registration, password reset and email notifications are unavailable"
        )

if not DEBUG:
    if SECRET_KEY == "local-development-only-change-me":
        raise RuntimeError("DJANGO_SECRET_KEY debe configurarse en producción.")
    if any(host in {"localhost", "127.0.0.1", "*"} for host in ALLOWED_HOSTS):
        raise RuntimeError("Configura DJANGO_ALLOWED_HOSTS explícitamente en producción.")
    SECURE_SSL_REDIRECT = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    CSRF_COOKIE_SECURE = True
    CSRF_COOKIE_HTTPONLY = True
    CSRF_COOKIE_SAMESITE = "Lax"
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"
    SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
    X_FRAME_OPTIONS = "DENY"
    if not CSRF_TRUSTED_ORIGINS:
        raise RuntimeError("Configura DJANGO_CSRF_TRUSTED_ORIGINS con el dominio HTTPS del panel.")
    if "*" in CORS_ALLOWED_ORIGINS:
        raise RuntimeError("DJANGO_CORS_ORIGINS no admite comodines en producción.")
    if CORS_ALLOW_ALL_ORIGINS:
        raise RuntimeError("CORS_ALLOW_ALL_ORIGINS no debe estar activo en producción (DEBUG=true).")
