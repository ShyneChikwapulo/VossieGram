"""Small text helpers for cleaning what the news sources send."""
import html
import re

from django.utils.html import strip_tags


def plain_text(markup):
    """Reduce HTML to plain text with single spaces."""
    text = html.unescape(strip_tags(markup or ''))
    return re.sub(r'\s+', ' ', text).strip()


def truncate(text, limit):
    if len(text) <= limit:
        return text
    return text[:limit - 1].rstrip() + '…'
