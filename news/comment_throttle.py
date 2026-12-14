"""A limit on how fast one person can post comments: a fixed window per person, kept in the cache.

Only comments that were actually posted count, so a rejected attempt (blank text, a bad reply target)
does not use up the allowance.
"""
import time

from django.conf import settings
from django.core.cache import cache


def now():
    return time.time()


def _key(user):
    return f'comment-posts:{user.pk}'


def _window(key):
    entry = cache.get(key)
    if not entry:
        return 0, 0
    count, expires = entry
    if expires <= now():
        cache.delete(key)
        return 0, 0
    return count, expires


def retry_after(user):
    """Seconds until this person may comment again, or 0 if they may comment now."""
    count, expires = _window(_key(user))
    if count >= settings.COMMENT_RATE_LIMIT:
        return max(1, int(expires - now()))
    return 0


def record(user):
    key = _key(user)
    current = now()
    count, expires = _window(key)
    if not count:
        expires = current + settings.COMMENT_RATE_WINDOW
    cache.set(key, (count + 1, expires), timeout=max(1, int(expires - current)))
