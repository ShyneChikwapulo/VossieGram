"""Record trimmed real responses from the news sources for use as test fixtures.

Usage:
    python scripts/capture_news_fixtures.py [group ...]

Groups: devto, hackernews, lobsters. With no group, all are recorded. The contact address for the User-Agent is
read from NEWS_CONTACT_EMAIL (or BOOKS_CONTACT_EMAIL) in the untracked .env file, so it never
has to be typed into a command. Only API responses are written to disk, never request URLs,
and other people's social handles and avatars are stripped.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / '.env')

OUT = ROOT / 'news' / 'tests' / 'fixtures'
CONTACT = (os.environ.get('NEWS_CONTACT_EMAIL') or os.environ.get('BOOKS_CONTACT_EMAIL') or '').strip()
USER_AGENT = f'VossieGram ({CONTACT})' if CONTACT else 'VossieGram'
ONLY = set(sys.argv[1:])

MAX_ITEMS = 5
MAX_TEXT = 600
HN = 'https://hacker-news.firebaseio.com/v0'


def wanted(group):
    return not ONLY or group in ONLY


def url_with(base, **params):
    return f'{base}?{urllib.parse.urlencode(params)}'


def trim(value, limit=MAX_ITEMS):
    """Shorten long lists and strings so fixtures stay small and readable."""
    if isinstance(value, list):
        return [trim(item, limit) for item in value[:limit]]
    if isinstance(value, dict):
        return {key: trim(item, limit) for key, item in value.items()}
    if isinstance(value, str) and len(value) > MAX_TEXT:
        return value[:MAX_TEXT] + '...'
    return value


def fetch(url, accept='application/json'):
    request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT, 'Accept': accept})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def write(name, data, limit):
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f'{name}.json'
    path.write_text(json.dumps(trim(data, limit), indent=2, ensure_ascii=False) + '\n')
    keys = list(data)[:8] if isinstance(data, dict) else type(data).__name__
    print(f'ok      {name}: {path.stat().st_size} bytes, top-level: {keys}')


def record(name, url, limit=MAX_ITEMS, transform=None, accept='application/json'):
    try:
        data = fetch(url, accept)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
        print(f'FAILED  {name}: {error}')
        return None
    if transform:
        data = transform(data)
    write(name, data, limit)
    return data


def devto_articles(data):
    """Keep what a link preview needs. Other people's social handles and avatars are not republished."""
    kept = []
    for article in data:
        article = dict(article)
        user = article.get('user') or {}
        article['user'] = {'name': user.get('name'), 'username': user.get('username')}
        organization = article.get('organization')
        if organization:
            article['organization'] = {'name': organization.get('name'), 'username': organization.get('username')}
        kept.append(article)
    return kept


if wanted('devto'):
    record(
        'devto_articles',
        url_with('https://dev.to/api/articles', per_page=5, top=7),
        transform=devto_articles,
        accept='application/vnd.forem.api-v1+json',
    )


def capture_hackernews():
    """The top-story ranking, plus real item records: top stories, one Ask HN and one job post."""
    try:
        top = fetch(f'{HN}/topstories.json')
        write('hackernews_topstories', top, limit=10)
        ids = top[:8] + fetch(f'{HN}/askstories.json')[:1] + fetch(f'{HN}/jobstories.json')[:1]
        items = []
        for item_id in ids:
            items.append(fetch(f'{HN}/item/{item_id}.json'))
            time.sleep(0.3)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
        print(f'FAILED  hackernews: {error}')
        return
    write('hackernews_items', [item for item in items if item], limit=20)


if wanted('hackernews'):
    capture_hackernews()


def lobsters_stories(data):
    """Keep what a link preview needs. Submitter profiles (avatars, bios) are not republished."""
    kept = []
    for story in data:
        story = dict(story)
        submitter = story.get('submitter_user')
        story['submitter_user'] = submitter.get('username') if isinstance(submitter, dict) else submitter
        kept.append(story)
    return kept


if wanted('lobsters'):
    record('lobsters_hottest', 'https://lobste.rs/hottest.json', limit=8, transform=lobsters_stories)
