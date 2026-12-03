"""Helpers every news source adapter needs."""
from datetime import timezone
from email.utils import parsedate_to_datetime

from django.utils.dateparse import parse_datetime

from news.links import canonical_url


def clean_url(value):
    """The link as given if it is a usable http(s) address, otherwise an empty string.

    Source data is untrusted: a `javascript:` link or a bare domain must never reach a page.
    """
    if not isinstance(value, str):
        return ''
    value = value.strip()
    try:
        canonical_url(value)
    except ValueError:
        return ''
    return value


def parse_time(value):
    """A timezone-aware datetime from an ISO 8601 string, or None if it cannot be read."""
    if not isinstance(value, str):
        return None
    try:
        moment = parse_datetime(value.strip())
    except ValueError:  # well formed but impossible, such as month 13
        return None
    if moment is None:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def parse_rfc822(value):
    """A timezone-aware datetime from an RFC 822 date (as RSS uses), or None if it cannot be read."""
    if not isinstance(value, str):
        return None
    try:
        moment = parsedate_to_datetime(value.strip())
    except (TypeError, ValueError, IndexError, OverflowError):
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)
