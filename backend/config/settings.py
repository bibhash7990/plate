"""
Django settings for the Plate meal-tracking API.

All environment-specific configuration is read from environment variables
(loaded from a local .env in development). Nothing operational is hardcoded:
DATABASE_URL, DAILY_GOAL_KCAL, CORS origins, secrets and the LLM key all
come from the environment.
"""
import os
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Load .env from the backend dir first, then the repo root (compose/host env
# always wins because load_dotenv does not override already-set variables).
load_dotenv(BASE_DIR / ".env")
load_dotenv(BASE_DIR.parent / ".env")


def env_bool(name: str, default: str = "False") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


# --- Core ---------------------------------------------------------------
SECRET_KEY = os.getenv("SECRET_KEY", "dev-insecure-change-me")
DEBUG = env_bool("DEBUG", "False")
ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1")

# Render (and most PaaS) inject the external hostname at runtime.
_render_host = os.getenv("RENDER_EXTERNAL_HOSTNAME")
if _render_host:
    ALLOWED_HOSTS.append(_render_host)

# --- Applications -------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "rest_framework",
    "corsheaders",
    "meals",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "meals.middleware.RequestLogMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": []},
    },
]

# --- Database -----------------------------------------------------------
# Local docker-compose sets DATABASE_URL to the postgres service; production
# points it at Neon. Same variable, two values.
DATABASES = {
    "default": dj_database_url.config(
        default=os.getenv(
            "DATABASE_URL", "postgres://plate:plate@localhost:5432/plate"
        ),
        conn_max_age=600,
    )
}

# --- I18N / TZ ----------------------------------------------------------
# UTC everywhere: timestamps are stored and returned in UTC, and TruncDate in
# /trends/ groups by the UTC calendar day.
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- DRF ----------------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_PAGINATION_CLASS": "meals.pagination.MealPagination",
    "PAGE_SIZE": 10,
    # No auth for this assessment API; keeps JSON POSTs free of CSRF friction.
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
}

# --- CORS ---------------------------------------------------------------
# Explicit whitelist only. Never a wildcard: the frontend origin(s) are listed
# in CORS_ALLOWED_ORIGINS (e.g. http://localhost:5173, https://plate.vercel.app).
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "http://localhost:5173")

# --- Domain config ------------------------------------------------------
DAILY_GOAL_KCAL = int(os.getenv("DAILY_GOAL_KCAL", "2000"))

# --- Bonus: AI quick-add ------------------------------------------------
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")

# --- Logging ------------------------------------------------------------
# One structured line per request is emitted by RequestLogMiddleware via the
# "request" logger.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "plain"},
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "request": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}
