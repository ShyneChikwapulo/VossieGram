"""Behind proxies, find the visitor's address and whether they used HTTPS, trusting only what we declare."""
from ipaddress import ip_address

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


def trusted_proxy_count(value):
    value = (value or '').strip() or '0'
    if not value.isdigit():
        raise ImproperlyConfigured('TRUSTED_PROXY_COUNT must be 0 or a positive whole number.')
    return int(value)


def client_address(remote_addr, forwarded_for, trusted_proxies):
    """Each trusted proxy appends one entry to X-Forwarded-For, so count from the right.

    Entries further left came from the caller and can say anything.
    """
    entries = [entry.strip() for entry in (forwarded_for or '').split(',') if entry.strip()]
    if not trusted_proxies or len(entries) < trusted_proxies:
        return remote_addr
    candidate = entries[-trusted_proxies]
    try:
        ip_address(candidate)
    except ValueError:
        return remote_addr
    return candidate


def secure_proxy_header(name):
    """The SECURE_PROXY_SSL_HEADER value for a header such as X-Forwarded-Proto, or None."""
    name = (name or '').strip()
    if not name:
        return None
    return ('HTTP_' + name.upper().replace('-', '_'), 'https')


class ClientAddressMiddleware:
    """Puts the visitor's address in REMOTE_ADDR, which is what the throttles read."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.META['REMOTE_ADDR'] = client_address(
            request.META.get('REMOTE_ADDR'),
            request.META.get('HTTP_X_FORWARDED_FOR'),
            settings.TRUSTED_PROXY_COUNT,
        )
        return self.get_response(request)
