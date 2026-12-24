import logging
import os

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F401,F403


class SingleLineFormatter(logging.Formatter):
    # Django logs each rejected host with the same traceback; one short line per
    # host is what makes a scan visible without letting a long Host fill the disk.
    def formatException(self, ei):
        return ""


SECRET_KEY = os.environ["SECRET_KEY"]

DEBUG = False

ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("ALLOWED_HOSTS", "").split(",")
    if host.strip()
]
if not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS:
    raise ImproperlyConfigured(
        "ALLOWED_HOSTS is missing, empty or '*'. List the host names this service "
        "answers to, separated by commas, for example: zipcode-api,localhost."
    )

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB"),
        "USER": os.environ.get("POSTGRES_USER"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD"),
        "HOST": os.environ.get("POSTGRES_HOST", "db"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
    }
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "single_line": {
            "()": SingleLineFormatter,
            "format": "{asctime} {levelname} {name} {message:.300}",
            "style": "{",
        },
    },
    "handlers": {
        "security_console": {
            "class": "logging.StreamHandler",
            "formatter": "single_line",
        },
    },
    "loggers": {
        "django.security.DisallowedHost": {
            "handlers": ["security_console"],
            "propagate": False,
        },
    },
}
