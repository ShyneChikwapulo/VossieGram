"""Small text helpers shared by the book source adapters."""
import html
import re

from django.utils.html import strip_tags

# Three-letter MARC language codes (Open Library, Internet Archive) to ISO 639-1.
LANGUAGES = {
    'eng': 'en', 'fre': 'fr', 'ger': 'de', 'spa': 'es', 'ita': 'it', 'por': 'pt',
    'dut': 'nl', 'rus': 'ru', 'lat': 'la', 'chi': 'zh', 'jpn': 'ja', 'afr': 'af',
    'zul': 'zu', 'xho': 'xh', 'sot': 'st', 'tsn': 'tn',
}
PARENTHETICAL = re.compile(r'\s*\([^)]*\)')


def plain_text(markup):
    """Reduce HTML to plain text."""
    text = html.unescape(strip_tags(markup or ''))
    return re.sub(r'\s+', ' ', text).strip()


def as_list(value):
    """Sources return a field as a missing value, a single value or a list; always give a list."""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value if item not in (None, '')]
    return [str(value)] if str(value) else []


def first(value):
    items = as_list(value)
    return items[0] if items else ''


def iso_languages(codes):
    return tuple(LANGUAGES[code] for code in as_list(codes) if code in LANGUAGES)


def display_name(name):
    """Turn 'Last, First (Full Name)' into 'First Last'."""
    name = PARENTHETICAL.sub('', name).strip()
    if ',' in name:
        last, given = (part.strip() for part in name.split(',', 1))
        return f'{given} {last}'.strip()
    return name


def truncate(text, limit):
    if len(text) <= limit:
        return text
    return text[:limit - 1].rstrip() + '…'
