import html
import re
from dataclasses import replace

from django.core.cache import cache
from django.utils.html import strip_tags

from library.books import ACCESS_OPEN, Book, Download

from .base import BookNotFound, ProviderError, ProviderPage
from .http import get_json

CATALOGUE_URL = 'https://openstax.org/apps/cms/api/books/'
PAGES_URL = 'https://openstax.org/apps/cms/api/v2/pages/'
DETAIL_FIELDS = (
    'description,cover_url,pdf_url,webview_rex_link,license_name,license_version,'
    'license_url,print_isbn_13,digital_isbn_13,book_subjects'
)

CATALOGUE_CACHE_KEY = 'library:openstax:catalogue:v1'
CATALOGUE_TTL = 24 * 60 * 60
SLUG = re.compile(r'[a-z0-9][a-z0-9-]*')


def plain_text(markup):
    """Reduce the HTML OpenStax uses for descriptions to plain text."""
    text = html.unescape(strip_tags(markup or ''))
    return re.sub(r'\s+', ' ', text).strip()


class OpenStaxProvider:
    """Free, openly licensed college textbooks from OpenStax.

    The whole catalogue (about 130 books) comes from one call, so it is cached
    and searched locally. Every book is a free textbook by definition.
    """

    name = 'openstax'
    label = 'OpenStax'

    def catalogue(self):
        books = cache.get(CATALOGUE_CACHE_KEY)
        if books is None:
            data = get_json(CATALOGUE_URL)
            books = [book for entry in data.get('books', []) if (book := self.parse(entry))]
            if not books:
                raise ProviderError('OpenStax returned an empty catalogue')
            cache.set(CATALOGUE_CACHE_KEY, books, CATALOGUE_TTL)
        return books

    def search(self, query, *, textbooks=False, free=False, page=1, per_page=20):
        words = query.lower().split()
        matches = [book for book in self.catalogue() if self.matches(book, words)]
        start = (page - 1) * per_page
        return ProviderPage(
            books=matches[start:start + per_page],
            total=len(matches),
            has_more=start + per_page < len(matches),
        )

    @staticmethod
    def matches(book, words):
        haystack = ' '.join([book.title, *book.subjects]).lower()
        return all(word in haystack for word in words)

    def parse(self, entry):
        if entry.get('book_state') != 'live':
            return None
        slug = (entry.get('slug') or '').removeprefix('books/')
        title = entry.get('title')
        if not title or not SLUG.fullmatch(slug):
            return None

        subjects = dict.fromkeys([*(entry.get('subjects') or []), *(entry.get('subject_categories') or [])])
        pdf_url = entry.get('pdf_url')

        return Book(
            provider=self.name,
            external_id=slug,
            title=title,
            authors=('OpenStax',),
            cover_url=entry.get('cover_url') or '',
            subjects=tuple(subjects),
            publisher='OpenStax',
            is_textbook=True,
            access=ACCESS_OPEN,
            info_url=f'https://openstax.org/details/books/{slug}',
            read_url=entry.get('webview_rex_link') or entry.get('webview_link') or '',
            downloads=(Download('PDF', pdf_url),) if pdf_url else (),
        )

    def detail(self, external_id):
        """The catalogue entry plus description, licence and ISBNs from the pages API."""
        if not SLUG.fullmatch(external_id):
            raise BookNotFound(external_id)
        book = next((b for b in self.catalogue() if b.external_id == external_id), None)
        if book is None:
            raise BookNotFound(external_id)

        try:
            data = get_json(PAGES_URL, {'type': 'books.Book', 'slug': external_id, 'fields': DETAIL_FIELDS})
        except ProviderError:
            return book  # the catalogue entry is still useful without the extras
        items = data.get('items') or []
        if not items:
            return book

        item = items[0]
        licence = ' '.join(part for part in (item.get('license_name'), item.get('license_version')) if part)
        isbns = tuple(
            isbn.replace('-', '') for isbn in (item.get('print_isbn_13'), item.get('digital_isbn_13')) if isbn
        )
        return replace(
            book,
            description=plain_text(item.get('description')),
            license=licence,
            isbns=isbns,
            cover_url=book.cover_url or item.get('cover_url') or '',
            read_url=book.read_url or item.get('webview_rex_link') or '',
        )
