from news.items import Item
from news.text import plain_text, truncate

from .base import ProviderError
from .common import clean_url, parse_time
from .http import get_json

HOTTEST_URL = 'https://lobste.rs/hottest.json'
SUMMARY_LIMIT = 300
# Version announcements rather than articles.
SKIP_TAGS = frozenset({'release'})


class LobstersProvider:
    """Hottest stories from Lobsters, through its public JSON endpoint. No key is needed.

    Lobsters is entirely about computing and its stories carry curated tags, so stories are kept
    even when none of those tags is one of our topics.
    """

    name = 'lobsters'
    requires_topic = False

    def fetch(self):
        data = get_json(HOTTEST_URL)
        if not isinstance(data, list):
            raise ProviderError('unexpected response shape')
        return [item for record in data if isinstance(record, dict) and (item := self.parse(record))]

    def parse(self, record):
        """Map one story to an Item, or None if it is not a story with a link we can use."""
        external_id = record.get('short_id')
        title = plain_text(record.get('title'))
        url = clean_url(record.get('url'))  # text-only posts have no link and are skipped
        published_at = parse_time(record.get('created_at'))
        if external_id in (None, '') or not title or not url or published_at is None:
            return None

        tags = self.tags(record)
        if SKIP_TAGS & set(tags):
            return None

        note = record.get('description_plain') or record.get('description')
        return Item(
            source=self.name,
            external_id=str(external_id),
            title=title,
            url=url,
            published_at=published_at,
            summary=truncate(plain_text(note), SUMMARY_LIMIT),
            author=self.author(record),
            tags=tags,
        )

    @staticmethod
    def tags(record):
        tags = record.get('tags')
        if not isinstance(tags, list):
            return ()
        return tuple(tag for raw in tags if raw and (tag := str(raw).strip().lower()))

    @staticmethod
    def author(record):
        """The submitter, but only when they wrote the piece themselves."""
        if record.get('user_is_author') is not True:
            return ''
        submitter = record.get('submitter_user')
        if isinstance(submitter, dict):
            submitter = submitter.get('username')
        return plain_text(submitter) if isinstance(submitter, str) else ''
