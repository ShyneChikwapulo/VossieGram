"""The database is chosen by DATABASE_URL: PostgreSQL when it is set, the local SQLite file when not."""
from urllib.parse import urlsplit

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

POSTGRES_SCHEMES = {'postgres', 'postgresql'}


def database_config(url, base_dir):
    url = (url or '').strip()
    if not url:
        return {'ENGINE': 'django.db.backends.sqlite3', 'NAME': base_dir / 'db.sqlite3'}
    if urlsplit(url).scheme not in POSTGRES_SCHEMES:
        # The value holds a password, so it is never repeated in the message.
        raise ImproperlyConfigured('DATABASE_URL must start with postgres:// or postgresql://.')
    # No persistent connections: Django advises against them under ASGI.
    return dj_database_url.parse(url, conn_max_age=0)
