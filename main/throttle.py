"""Slow down password guessing by limiting failed sign-in attempts.

Failures are counted per username (case-insensitively, whether or not the account
exists, so responses never reveal which usernames are real) and per client address,
inside a fixed time window. Keys are hashed so usernames never appear in the cache.
"""
import hashlib
import time

from django.conf import settings
from django.core.cache import cache


def now():
    return time.time()


def _key(kind, value):
    digest = hashlib.sha256(value.strip().lower().encode()).hexdigest()
    return f'login-failures:{kind}:{digest}'


def client_ip(request):
    # Behind a reverse proxy this is the proxy's address; the deployment setup has
    # to decide which forwarded header, if any, can be trusted before changing it.
    return request.META.get('REMOTE_ADDR', '')


def _failures(key):
    entry = cache.get(key)
    if not entry:
        return 0, 0
    count, expires = entry
    if expires <= now():
        cache.delete(key)
        return 0, 0
    return count, expires


def retry_after(username, ip):
    """Seconds until another attempt is allowed, or 0 if the attempt may go ahead."""
    waits = []
    checks = (
        ('user', username, settings.LOGIN_ATTEMPT_LIMIT),
        ('ip', ip, settings.LOGIN_IP_LIMIT),
    )
    for kind, value, limit in checks:
        count, expires = _failures(_key(kind, value))
        if count >= limit:
            waits.append(max(1, int(expires - now())))
    return max(waits, default=0)


def record_failure(username, ip):
    window = settings.LOGIN_ATTEMPT_WINDOW
    current = now()
    for kind, value in (('user', username), ('ip', ip)):
        key = _key(kind, value)
        count, expires = _failures(key)
        if not count:
            expires = current + window
        cache.set(key, (count + 1, expires), timeout=max(1, int(expires - current)))


def reset(username):
    cache.delete(_key('user', username))
