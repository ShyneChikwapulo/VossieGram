"""A limit on how often one person can do something: a fixed window per person and action, in the cache.

Callers record only actions that succeeded. The limit for an action called "vote" is read from
VOTE_RATE_LIMIT and VOTE_RATE_WINDOW.
"""
import time

from django.conf import settings
from django.core.cache import cache


def now():
    return time.time()


def _key(action, user):
    return f'rate:{action}:{user.pk}'


def _window(key):
    count, expires = cache.get(key) or (0, 0)
    if expires <= now():
        return 0, 0
    return count, expires


def retry_after(action, user):
    """Seconds until this person may do this again, or 0 if they may do it now."""
    count, expires = _window(_key(action, user))
    if count >= getattr(settings, f'{action.upper()}_RATE_LIMIT'):
        return max(1, int(expires - now()))
    return 0


def record(action, user):
    key = _key(action, user)
    current = now()
    count, expires = _window(key)
    if not count:
        expires = current + getattr(settings, f'{action.upper()}_RATE_WINDOW')
    cache.set(key, (count + 1, expires), timeout=max(1, int(expires - current)))
