from urllib.parse import urlparse

from django import template

from library.service import PROVIDERS

register = template.Library()


@register.filter
def safe_url(value):
    """Return the URL only if it is an absolute http(s) URL, else an empty string."""
    try:
        parsed = urlparse(value or '')
    except ValueError:
        return ''
    if parsed.scheme in ('http', 'https') and parsed.netloc:
        return value
    return ''


@register.filter
def source_label(name):
    provider = PROVIDERS.get(name)
    return provider.label if provider else name
