from news.items import Item
from news.text import plain_text, truncate

from .base import ProviderError
from .common import clean_url, parse_time
from .http import get_json

ARTICLES_URL = 'https://dev.to/api/articles'
# Forem selects its v1 response format with this Accept header.
API_ACCEPT = 'application/vnd.forem.api-v1+json'
PER_PAGE = 30
TOP_DAYS = 7  # the most popular articles of the last week, not simply the newest
SUMMARY_LIMIT = 300
# Community chatter rather than engineering articles.
SKIP_TAGS = frozenset({'watercooler', 'weeklyretro'})


class DevToProvider:
    """Popular articles from DEV (dev.to), through its public Forem API. No key is needed."""

    name = 'devto'
    requires_topic = False  # DEV is a developer site, so articles are kept even without a topic

    def fetch(self):
        data = get_json(ARTICLES_URL, {'per_page': PER_PAGE, 'top': TOP_DAYS}, accept=API_ACCEPT)
        if not isinstance(data, list):
            raise ProviderError('unexpected response shape')
        return [item for record in data if isinstance(record, dict) and (item := self.parse(record))]

    def parse(self, record):
        """Map one API record to an Item, or None if it is not a usable article."""
        if record.get('type_of', 'article') != 'article':
            return None

        external_id = record.get('id')
        title = plain_text(record.get('title'))
        url = clean_url(record.get('url'))
        published_at = parse_time(record.get('published_at'))
        if external_id in (None, '') or not title or not url or published_at is None:
            return None

        tags = self.tags(record)
        if SKIP_TAGS & set(tags):
            return None

        return Item(
            source=self.name,
            external_id=str(external_id),
            title=title,
            url=url,
            published_at=published_at,
            canonical_url=clean_url(record.get('canonical_url')),
            summary=truncate(plain_text(record.get('description')), SUMMARY_LIMIT),
            image_url=clean_url(record.get('cover_image')),
            author=self.author(record),
            tags=tags,
        )

    @staticmethod
    def tags(record):
        tag_list = record.get('tag_list')
        if isinstance(tag_list, str):
            tag_list = tag_list.split(',')
        elif not isinstance(tag_list, list):
            tags = record.get('tags')
            tag_list = tags.split(',') if isinstance(tags, str) else []
        return tuple(tag for raw in tag_list if raw and (tag := str(raw).strip().lower()))

    @staticmethod
    def author(record):
        user = record.get('user')
        if not isinstance(user, dict):
            return ''
        return plain_text(user.get('name')) or plain_text(user.get('username'))
