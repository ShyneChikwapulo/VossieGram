"""Slow down invite code guessing by limiting wrong codes per client address.

A code is not tied to anyone's identity, so the only thing to count against is the
address the guesses come from. Only a wrong, used or expired code counts; other
sign-up mistakes do not. Keys are hashed so addresses never appear in the cache.
"""
import hashlib
import time

from django.conf import settings
from django.core.cache import cache

from main.throttle import client_ip  # noqa: F401  (one place decides which address to trust)


def now():
    return time.time()


def _key(ip):
    return 'invite-failures:' + hashlib.sha256(ip.strip().lower().encode()).hexdigest()


def _failures(key):
    entry = cache.get(key)
    if not entry:
        return 0, 0
    count, expires = entry
    if expires <= now():
        cache.delete(key)
        return 0, 0
    return count, expires


def retry_after(ip):
    """Seconds until another attempt is allowed, or 0 if the attempt may go ahead."""
    count, expires = _failures(_key(ip))
    if count >= settings.INVITE_ATTEMPT_LIMIT:
        return max(1, int(expires - now()))
    return 0


def record_failure(ip):
    key = _key(ip)
    current = now()
    count, expires = _failures(key)
    if not count:
        expires = current + settings.INVITE_ATTEMPT_WINDOW
    cache.set(key, (count + 1, expires), timeout=max(1, int(expires - current)))
