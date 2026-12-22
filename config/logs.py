"""Logging to stdout: readable text by default, one JSON object per line with LOG_FORMAT=json."""
import json
import logging
from datetime import datetime, timezone

from django.core.exceptions import ImproperlyConfigured

FORMATS = {'text', 'json'}


class JsonFormatter(logging.Formatter):
    def format(self, record):
        entry = {
            'time': datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            'level': record.levelname,
            'logger': record.name,
            'message': record.getMessage(),
        }
        if record.exc_info:
            entry['exception'] = self.formatException(record.exc_info)
        return json.dumps(entry)


def logging_config(name, level):
    name = name or 'text'
    if name not in FORMATS:
        raise ImproperlyConfigured('LOG_FORMAT must be "text" or "json".')
    return {
        'version': 1,
        'disable_existing_loggers': False,
        'formatters': {
            'text': {'format': '%(levelname)s %(name)s: %(message)s'},
            'json': {'()': 'config.logs.JsonFormatter'},
        },
        'handlers': {
            'console': {'class': 'logging.StreamHandler', 'stream': 'ext://sys.stdout', 'formatter': name},
        },
        'root': {'handlers': ['console'], 'level': level},
        'loggers': {
            # Replaces Django's own handlers, which print nothing when DEBUG is off.
            'django': {'handlers': [], 'level': level, 'propagate': True},
            # Server errors only: every 404 would otherwise be a warning.
            'django.request': {'level': 'ERROR'},
        },
    }
