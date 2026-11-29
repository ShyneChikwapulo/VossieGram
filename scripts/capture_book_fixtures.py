"""Record trimmed real responses from the book APIs for use as test fixtures.

Usage:
    BOOKS_CONTACT_EMAIL=you@example.com python scripts/capture_book_fixtures.py [group ...]

Groups: openlibrary, gutendex, openstax, google. With no group, all are recorded.
Set GOOGLE_BOOKS_API_KEY to record the google group.
Only API responses are written to disk, never request URLs or keys.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / 'library' / 'tests' / 'fixtures'
CONTACT = os.environ.get('BOOKS_CONTACT_EMAIL', '').strip()
USER_AGENT = f'VossieGram ({CONTACT})' if CONTACT else 'VossieGram'
GOOGLE_KEY = os.environ.get('GOOGLE_BOOKS_API_KEY', '').strip()
ONLY = set(sys.argv[1:])

MAX_ITEMS = 5
MAX_TEXT = 600


def wanted(group):
    return not ONLY or group in ONLY


def url_with(base, **params):
    return f'{base}?{urllib.parse.urlencode(params)}'


def trim(value):
    """Shorten long lists and strings so fixtures stay small and readable."""
    if isinstance(value, list):
        return [trim(item) for item in value[:MAX_ITEMS]]
    if isinstance(value, dict):
        return {key: trim(item) for key, item in value.items()}
    if isinstance(value, str) and len(value) > MAX_TEXT:
        return value[:MAX_TEXT] + '...'
    return value


def fetch(url):
    request = urllib.request.Request(
        url, headers={'User-Agent': USER_AGENT, 'Accept': 'application/json'}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def record(name, url):
    try:
        data = fetch(url)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
        print(f'FAILED  {name}: {error}')
        return None
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f'{name}.json'
    path.write_text(json.dumps(trim(data), indent=2, ensure_ascii=False) + '\n')
    keys = list(data)[:8] if isinstance(data, dict) else type(data).__name__
    print(f'ok      {name}: {path.stat().st_size} bytes, top-level: {keys}')
    return data


def pause():
    time.sleep(1.2)  # Open Library allows about 1 request per second


if wanted('openlibrary'):
    search = record(
        'openlibrary_search',
        url_with('https://openlibrary.org/search.json', q='calculus', limit=3, fields='*'),
    )
    pause()
    record(
        'openlibrary_textbooks',
        url_with('https://openlibrary.org/search.json', q='subject:textbooks calculus', limit=3, fields='*'),
    )
    pause()
    if search and search.get('docs'):
        record('openlibrary_work', f"https://openlibrary.org{search['docs'][0]['key']}.json")

if wanted('gutendex'):
    record('gutendex_search', url_with('https://gutendex.com/books', search='algebra'))

if wanted('openstax'):
    record('openstax_books', 'https://openstax.org/apps/cms/api/books/')
    record(
        'openstax_book_detail',
        url_with(
            'https://openstax.org/apps/cms/api/v2/pages/',
            type='books.Book',
            slug='algebra-and-trigonometry',
            fields='description,cover_url,pdf_url,webview_rex_link,license_name,license_version,'
                   'license_url,print_isbn_13,digital_isbn_13,book_subjects',
        ),
    )

if wanted('google'):
    if GOOGLE_KEY:
        record(
            'google_volumes',
            url_with(
                'https://www.googleapis.com/books/v1/volumes',
                q='calculus', printType='books', maxResults=5, key=GOOGLE_KEY,
            ),
        )
    else:
        print('skipped google_volumes: set GOOGLE_BOOKS_API_KEY to record it')
