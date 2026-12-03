"""Fetching articles from every source and storing them.

One run (see the fetch_news command) asks each source for its articles in parallel, then stores
them one source at a time. A source that fails is reported and skipped, and the others carry on.
Because this is a scheduled batch job, a failing source is simply tried again on the next run.
"""
import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from . import topics
from .classify import classify
from .links import canonical_url
from .models import Article, hash_url
from .providers.base import ProviderError
from .providers.devto import DevToProvider
from .providers.freecodecamp import FreeCodeCampProvider
from .providers.hackernews import HackerNewsProvider
from .providers.lobsters import LobstersProvider
from .text import truncate

logger = logging.getLogger(__name__)

# In priority order. When two sources carry the same link, the earlier one keeps it, so the
# sources with the richest metadata come first.
PROVIDER_CLASSES = (DevToProvider, FreeCodeCampProvider, LobstersProvider, HackerNewsProvider)


@dataclass
class SourceResult:
    """What happened to one source in a run. fetched = skipped + duplicates + created + updated."""

    source: str
    fetched: int = 0
    skipped: int = 0
    duplicates: int = 0
    created: int = 0
    updated: int = 0
    error: str = ''

    @property
    def ok(self):
        return not self.error


def default_providers():
    """The sources switched on by NEWS_SOURCES, always in priority order."""
    enabled = set(settings.NEWS_SOURCES)
    return [provider_class() for provider_class in PROVIDER_CLASSES if provider_class.name in enabled]


def ingest(providers=None, now=None):
    """Fetch from each provider and store what comes back. Returns one SourceResult per provider."""
    providers = default_providers() if providers is None else list(providers)
    if not providers:
        return []
    now = now or timezone.now()

    # The network part runs in parallel; everything that touches the database stays on this thread.
    with ThreadPoolExecutor(max_workers=len(providers)) as pool:
        fetched = list(pool.map(_fetch, providers))

    topic_rows = topics.ensure_topics()
    claimed = {}  # url_hash -> article pk, shared across sources so the first source keeps a link
    results = []
    for provider, (items, error) in zip(providers, fetched):
        result = SourceResult(provider.name)
        results.append(result)
        if error:
            result.error = error
            continue
        result.fetched = len(items)
        with transaction.atomic():
            _store(provider, items, result, claimed, topic_rows, now)
    return results


def _fetch(provider):
    try:
        return provider.fetch(), ''
    except ProviderError as error:
        logger.warning('News source %s failed: %s', provider.name, error)
        return [], str(error)
    except Exception as error:  # a bug in one adapter must not take the other sources down
        logger.exception('News source %s crashed', provider.name)
        return [], f'unexpected error ({type(error).__name__})'


def _max(field):
    return Article._meta.get_field(field).max_length


def _prepare(item):
    """Fit an Item to what the model can store, or return None if it cannot be stored."""
    title = truncate(' '.join(item.title.split()), _max('title'))
    if not title or not item.external_id or len(item.external_id) > _max('external_id'):
        return None
    if len(item.url) > _max('url'):
        return None
    try:
        own = canonical_url(item.url)
    except ValueError:
        return None
    try:
        link = canonical_url(item.dedupe_url)
    except ValueError:
        link = own  # an unusable canonical address does not stop the article being stored
    return {
        'external_id': item.external_id,
        'title': title,
        'url': item.url,
        'url_hash': hash_url(link),
        'summary': truncate(item.summary, _max('summary')),
        'image_url': item.image_url if len(item.image_url) <= _max('image_url') else '',
        'author': truncate(item.author, _max('author')),
        'published_at': item.published_at,
    }


def _store(provider, items, result, claimed, topic_rows, now):
    prepared = []
    for item in items:
        fields = _prepare(item)
        slugs = classify(item.tags, item.title)
        if fields is None or (provider.requires_topic and not slugs):
            result.skipped += 1
            continue
        prepared.append((fields, slugs))

    existing = {
        article.external_id: article
        for article in Article.objects.filter(
            source=provider.name, external_id__in=[fields['external_id'] for fields, _ in prepared],
        )
    }
    unknown = {fields['url_hash'] for fields, _ in prepared} - set(claimed)
    claimed.update(Article.objects.filter(url_hash__in=unknown).values_list('url_hash', 'pk'))

    seen = set()
    for fields, slugs in prepared:
        if fields['external_id'] in seen:
            result.duplicates += 1
            continue
        seen.add(fields['external_id'])

        article = existing.get(fields['external_id'])
        if article is None:
            if fields['url_hash'] in claimed:
                result.duplicates += 1  # the same link is already stored, from this or another source
                continue
            try:
                with transaction.atomic():
                    article = Article.objects.create(source=provider.name, fetched_at=now, **fields)
            except IntegrityError:
                result.duplicates += 1  # another run stored it a moment ago
                continue
            claimed[article.url_hash] = article.pk
            result.created += 1
        else:
            _refresh(article, fields, claimed, now)
            result.updated += 1
        article.topics.set([topic_rows[slug] for slug in slugs])


def _refresh(article, fields, claimed, now):
    """Update an article we already have. Its identity, date and hidden flag are left alone."""
    new_hash = fields['url_hash']
    if new_hash != article.url_hash and new_hash not in claimed:
        claimed.pop(article.url_hash, None)
        claimed[new_hash] = article.pk
        article.url, article.url_hash = fields['url'], new_hash
    article.title = fields['title']
    article.summary = fields['summary']
    article.image_url = fields['image_url']
    article.author = fields['author']
    article.fetched_at = now
    article.save(update_fields=['url', 'url_hash', 'title', 'summary', 'image_url', 'author', 'fetched_at'])
