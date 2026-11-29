import re

from library.books import ACCESS_OPEN, Book, Download

from .base import BookNotFound, ProviderPage
from .http import get_json

BOOKS_URL = 'https://gutendex.com/books'

# (MIME type prefix, label) in the order downloads are offered.
DOWNLOAD_TYPES = (
    ('application/epub+zip', 'EPUB'),
    ('application/pdf', 'PDF'),
    ('application/x-mobipocket-ebook', 'Kindle (MOBI)'),
    ('text/plain', 'Plain text'),
)
PARENTHETICAL = re.compile(r'\s*\([^)]*\)')
MAX_SUBJECTS = 8


def display_name(name):
    """Turn 'Last, First (Full Name)' into 'First Last'."""
    name = PARENTHETICAL.sub('', name).strip()
    if ',' in name:
        last, first = (part.strip() for part in name.split(',', 1))
        return f'{first} {last}'.strip()
    return name


def first_format(formats, prefix):
    return next((url for mime, url in formats.items() if mime.startswith(prefix)), '')


class GutendexProvider:
    """Public-domain books from Project Gutenberg, through the Gutendex API.

    Gutendex has no textbook filter and no page-size option, so the textbooks,
    free and per_page arguments are accepted for interface compatibility only.
    """

    name = 'gutendex'
    label = 'Project Gutenberg'

    def search(self, query, *, textbooks=False, free=False, page=1, per_page=None):
        params = {'page': page}
        if query.strip():
            params['search'] = query.strip()
        data = get_json(BOOKS_URL, params)
        books = [book for item in data.get('results', []) if (book := self.parse(item))]
        return ProviderPage(
            books=books,
            total=int(data.get('count') or 0),
            has_more=bool(data.get('next')),
        )

    def parse(self, item):
        book_id = item.get('id')
        title = item.get('title')
        if book_id is None or not title or item.get('media_type') != 'Text':
            return None

        formats = item.get('formats') or {}
        subjects = item.get('subjects') or []
        summaries = item.get('summaries') or []
        downloads = tuple(
            Download(label, url)
            for prefix, label in DOWNLOAD_TYPES
            if (url := first_format(formats, prefix))
        )

        return Book(
            provider=self.name,
            external_id=str(book_id),
            title=title,
            authors=tuple(display_name(a['name']) for a in item.get('authors') or [] if a.get('name')),
            description=summaries[0] if summaries else '',
            cover_url=first_format(formats, 'image/jpeg'),
            subjects=tuple(subjects[:MAX_SUBJECTS]),
            languages=tuple(item.get('languages') or ()),
            license='Public domain (US)' if item.get('copyright') is False else '',
            is_textbook=any('textbook' in subject.lower() for subject in subjects),
            access=ACCESS_OPEN,
            info_url=f'https://www.gutenberg.org/ebooks/{book_id}',
            read_url=first_format(formats, 'text/html'),
            downloads=downloads,
        )

    def detail(self, external_id):
        """Look one book up by its Project Gutenberg id."""
        if not (external_id.isascii() and external_id.isdigit()):
            raise BookNotFound(external_id)

        data = get_json(BOOKS_URL, {'ids': external_id})
        for item in data.get('results', []):
            if str(item.get('id')) == external_id:
                book = self.parse(item)
                if book:
                    return book
        raise BookNotFound(external_id)
