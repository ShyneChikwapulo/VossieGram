from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from news.items import Item

from .base import ProviderError
from .common import clean_url
from .http import get_json

BASE = 'https://hacker-news.firebaseio.com/v0'
TOPSTORIES_URL = f'{BASE}/topstories.json'
ITEM_URL = BASE + '/item/{id}.json'
STORY_LIMIT = 30  # how many of the top stories to look at
WORKERS = 5  # small on purpose: the API has no stated limit, but it is not ours to hammer


def unix_time(value):
    """A timezone-aware datetime from Unix seconds, or None if it cannot be read."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return datetime.fromtimestamp(value, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


class HackerNewsProvider:
    """Top stories from Hacker News, through its official Firebase API. No key is needed.

    The API gives a ranked list of ids and then one record per story, with no summary, image
    or tags, so a story's topic can only come from its title. The front page is not all
    software, which is why articles from this source must match a topic to be kept.
    """

    name = 'hackernews'
    requires_topic = True

    def fetch(self):
        ranking = get_json(TOPSTORIES_URL)
        if not isinstance(ranking, list):
            raise ProviderError('unexpected response shape')
        ids = [item_id for item_id in ranking if isinstance(item_id, int) and not isinstance(item_id, bool)]
        ids = ids[:STORY_LIMIT]

        items, failures = [], 0
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            for record, error in pool.map(self._lookup, ids):  # map keeps the ranking order
                if error is not None:
                    failures += 1
                elif isinstance(record, dict) and (item := self.parse(record)):
                    items.append(item)

        if ids and failures == len(ids):
            # Better a visible error than a feed that silently goes empty.
            raise ProviderError('every story lookup failed')
        return items

    @staticmethod
    def _lookup(item_id):
        try:
            return get_json(ITEM_URL.format(id=item_id)), None
        except ProviderError as error:
            return None, error

    def parse(self, record):
        """Map one item record to an Item, or None if it is not a story with a link."""
        if record.get('type') != 'story' or record.get('dead') or record.get('deleted'):
            return None

        external_id = record.get('id')
        title = ' '.join(str(record.get('title') or '').split())
        url = clean_url(record.get('url'))  # Ask HN posts have no link and are skipped
        published_at = unix_time(record.get('time'))
        if external_id in (None, '') or not title or not url or published_at is None:
            return None

        return Item(
            source=self.name,
            external_id=str(external_id),
            title=title,
            url=url,
            published_at=published_at,
        )
