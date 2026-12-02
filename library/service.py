import hashlib
import json
import logging
import re
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass, field, replace
from itertools import zip_longest

from django.conf import settings
from django.core.cache import cache

from .books import ACCESS_BORROW, ACCESS_INFO, ACCESS_OPEN
from .providers.base import BookNotFound, ProviderError
from .providers.gutendex import GutendexProvider
from .providers.internetarchive import InternetArchiveProvider
from .providers.openlibrary import OpenLibraryProvider
from .providers.openstax import OpenStaxProvider

logger = logging.getLogger(__name__)

KIND_ALL = 'all'
KIND_TEXTBOOKS = 'textbooks'
KIND_FREE = 'free'
KINDS = (KIND_ALL, KIND_TEXTBOOKS, KIND_FREE)

PROVIDERS = {
    provider.name: provider
    for provider in (
        OpenStaxProvider(), OpenLibraryProvider(), InternetArchiveProvider(), GutendexProvider(),
    )
}

# Which sources answer each kind of search, in priority order. Gutenberg has no
# textbook filter, so it only takes part in the other two.
SOURCES = {
    KIND_ALL: ('openstax', 'openlibrary', 'internetarchive', 'gutendex'),
    KIND_TEXTBOOKS: ('openstax', 'openlibrary', 'internetarchive'),
    KIND_FREE: ('openstax', 'gutendex', 'internetarchive', 'openlibrary'),
}

SEARCH_TTL = 60 * 60
BOOK_TTL = 24 * 60 * 60
ACCESS_RANK = {ACCESS_OPEN: 0, ACCESS_BORROW: 1, ACCESS_INFO: 2}


@dataclass
class SearchResult:
    books: list = field(default_factory=list)
    total: int = 0
    page: int = 1
    has_more: bool = False
    failed: list = field(default_factory=list)  # labels of sources that could not be reached


def cache_key(prefix, *parts):
    return f'library:{prefix}:v1:' + hashlib.sha1(json.dumps(parts).encode()).hexdigest()


def normalise(text):
    return re.sub(r'[\W_]+', ' ', text.lower()).strip()


def dedupe(books):
    """Collapse the same book from different sources, keeping the most readable copy.

    Two entries are the same book when their normalised title and first author
    match, or when they share an ISBN. The kept entry stays where the first copy
    was and borrows a cover or description from the copy it replaces.
    """
    kept = []
    by_fingerprint = {}
    by_isbn = {}
    for book in books:
        fingerprint = (normalise(book.title), normalise(book.authors[0]) if book.authors else '')
        index = by_fingerprint.get(fingerprint)
        if index is None:
            index = next((by_isbn[isbn] for isbn in book.isbns if isbn in by_isbn), None)

        if index is None:
            index = len(kept)
            kept.append(book)
        elif ACCESS_RANK.get(book.access, 3) < ACCESS_RANK.get(kept[index].access, 3):
            previous = kept[index]
            kept[index] = replace(
                book,
                cover_url=book.cover_url or previous.cover_url,
                description=book.description or previous.description,
            )

        by_fingerprint.setdefault(fingerprint, index)
        for isbn in book.isbns:
            by_isbn.setdefault(isbn, index)
    return kept


def down_key(name):
    return f'library:source-down:v1:{name}'


def mark_down(name):
    """Skip a failing source for a while so that every search does not wait on it."""
    cache.set(down_key(name), True, settings.BOOKS_SOURCE_COOLDOWN)


def wait_for_sources(futures):
    """Wait for the sources, but stop soon after the first successful answer.

    Once one source has answered, the others get a short grace period, so a slow
    source costs the reader a couple of seconds at most instead of the full deadline.
    """
    hard_end = time.monotonic() + settings.BOOKS_SEARCH_DEADLINE
    soft_end = None
    pending, done = set(futures), set()
    while pending:
        end = hard_end if soft_end is None else min(hard_end, soft_end)
        remaining = end - time.monotonic()
        if remaining <= 0:
            break
        finished, pending = wait(pending, timeout=remaining, return_when=FIRST_COMPLETED)
        if not finished:
            break
        done |= finished
        if soft_end is None and any(future.exception() is None for future in finished):
            soft_end = time.monotonic() + settings.BOOKS_SEARCH_GRACE
    return done


def query_sources(providers, names, query, kind, page, per_page):
    """Ask the named sources in parallel. A failing source is reported, never raised."""
    pages, failed, active = {}, [], []
    for name in names:
        if cache.get(down_key(name)):
            failed.append(providers[name].label)  # failed recently: skipped for the cooldown
        else:
            active.append(name)
    if not active:
        return pages, failed

    pool = ThreadPoolExecutor(max_workers=len(active))
    try:
        futures = {
            name: pool.submit(
                providers[name].search,
                query,
                textbooks=kind == KIND_TEXTBOOKS,
                free=kind == KIND_FREE,
                page=page,
                per_page=per_page,
            )
            for name in active
        }
        done = wait_for_sources(list(futures.values()))
        for name, future in futures.items():
            label = providers[name].label
            if future not in done:
                logger.warning('Book source %s did not answer in time', name)
                mark_down(name)
                failed.append(label)
                continue
            try:
                pages[name] = future.result()
            except ProviderError as error:
                logger.warning('Book source %s unavailable: %s', name, error)
                mark_down(name)
                failed.append(label)
            except Exception:
                logger.exception('Book source %s failed unexpectedly', name)
                mark_down(name)
                failed.append(label)
    finally:
        # A source that missed the deadline keeps running until its own request
        # timeout; do not wait for it.
        pool.shutdown(wait=False, cancel_futures=True)
    return pages, failed


def search_books(query='', kind=KIND_ALL, page=1, per_page=20, providers=None):
    providers = PROVIDERS if providers is None else providers
    query = ' '.join(query.split())
    kind = kind if kind in KINDS else KIND_ALL
    page = max(1, page)

    key = cache_key('search', query.lower(), kind, page, per_page)
    cached = cache.get(key)
    if cached is not None:
        return cached

    names = [name for name in SOURCES[kind] if name in providers]
    pages, failed = query_sources(providers, names, query, kind, page, per_page)

    # Sources whose search entries are complete need no second request for the book page.
    for name, source_page in pages.items():
        if getattr(providers[name], 'search_results_are_complete', False):
            for book in source_page.books:
                cache.set(cache_key('book', name, book.external_id), book, BOOK_TTL)

    groups = [pages[name].books for name in names if name in pages]
    interleaved = [book for group in zip_longest(*groups) for book in group if book is not None]
    result = SearchResult(
        books=dedupe(interleaved),
        total=sum(p.total for p in pages.values()),
        page=page,
        has_more=any(p.has_more for p in pages.values()),
        failed=failed,
    )
    if not failed:
        cache.set(key, result, SEARCH_TTL)
    return result


def get_book(provider_name, external_id, providers=None):
    """Full record for one book. Raises BookNotFound or ProviderError."""
    providers = PROVIDERS if providers is None else providers
    provider = providers.get(provider_name)
    if provider is None:
        raise BookNotFound(provider_name)

    key = cache_key('book', provider_name, external_id)
    book = cache.get(key)
    if book is None:
        book = provider.detail(external_id)
        cache.set(key, book, BOOK_TTL)
    return book
