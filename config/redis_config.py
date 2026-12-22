"""With REDIS_URL set, the cache and the channel layer live in Redis and are shared by every process.

Without it both stay in memory, which is only correct for a single process.
"""
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured

SCHEMES = {'redis', 'rediss'}


def _redis_url(url):
    url = (url or '').strip()
    if url and urlsplit(url).scheme not in SCHEMES:
        # The value may hold a password, so it is never repeated in the message.
        raise ImproperlyConfigured('REDIS_URL must start with redis:// or rediss://.')
    return url


def cache_config(url):
    url = _redis_url(url)
    if not url:
        return {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}
    return {'BACKEND': 'django.core.cache.backends.redis.RedisCache', 'LOCATION': url}


def channel_layers_config(url):
    url = _redis_url(url)
    if not url:
        return {'BACKEND': 'channels.layers.InMemoryChannelLayer'}
    return {'BACKEND': 'channels_redis.core.RedisChannelLayer', 'CONFIG': {'hosts': [url]}}
