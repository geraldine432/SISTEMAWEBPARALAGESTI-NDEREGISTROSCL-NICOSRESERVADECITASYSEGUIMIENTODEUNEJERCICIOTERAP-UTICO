import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
# Load local environment overrides from an ignored .env file without extra dependencies.
ENV_FILE = BASE_DIR / ".env"
if ENV_FILE.is_file():
    for raw_line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if value[:1] == value[-1:] and value.startswith(("\"", "'")):
            value = value[1:-1]
        if key:
            os.environ.setdefault(key, value)
MEDIA_ROOT = BASE_DIR / "private_uploads"
SECRET_KEY = os.environ.get("FIMED_SECRET_KEY", "solo-desarrollo-cambiar-antes-de-produccion")
DEBUG = os.environ.get("FIMED_DEBUG", "true").lower() == "true"
ALLOWED_HOSTS = [host.strip() for host in os.environ.get("FIMED_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",") if host.strip()]

INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles", "core",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware", "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware", "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware", "django.contrib.messages.middleware.MessageMiddleware",
]
ROOT_URLCONF = "fimed.urls"
CSRF_FAILURE_VIEW = "core.views.csrf_failure"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"], "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request", "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages", "core.context_processors.fimed_permissions",
    ]},
}]
WSGI_APPLICATION = "fimed.wsgi.application"
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}
LANGUAGE_CODE = "es"
TIME_ZONE = "America/La_Paz"
FIMED_BUSINESS_START = os.environ.get("FIMED_BUSINESS_START", "09:00")
FIMED_BUSINESS_END = os.environ.get("FIMED_BUSINESS_END", "16:00")
FIMED_STUN_SERVER = os.environ.get("FIMED_STUN_SERVER", "stun:stun.l.google.com:19302")
FIMED_PUBLIC_BASE_URL = os.environ.get("FIMED_PUBLIC_BASE_URL", "").rstrip("/")
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
EMAIL_HOST = os.environ.get("FIMED_EMAIL_HOST", "")
EMAIL_PORT = int(os.environ.get("FIMED_EMAIL_PORT", "587"))
EMAIL_USE_TLS = os.environ.get("FIMED_EMAIL_USE_TLS", "true").lower() == "true"
EMAIL_USE_SSL = os.environ.get("FIMED_EMAIL_USE_SSL", "false").lower() == "true"
EMAIL_TIMEOUT = int(os.environ.get("FIMED_EMAIL_TIMEOUT", "15"))
if EMAIL_USE_TLS and EMAIL_USE_SSL:
    raise ValueError("Configura solo uno: FIMED_EMAIL_USE_TLS o FIMED_EMAIL_USE_SSL")
EMAIL_HOST_USER = os.environ.get("FIMED_EMAIL_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("FIMED_EMAIL_PASSWORD", "")
DEFAULT_FROM_EMAIL = os.environ.get("FIMED_DEFAULT_FROM_EMAIL", EMAIL_HOST_USER or "no-reply@fimed.local")

USE_I18N = True
USE_TZ = True
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "imagenes"]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "home"

# Defaults remain convenient for local development. Set FIMED_DEBUG=false and
# configure a real secret key, allowed hosts and HTTPS before deployment.
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True
if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
