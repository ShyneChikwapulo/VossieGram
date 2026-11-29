from library.books import ACCESS_BORROW, ACCESS_INFO, ACCESS_OPEN, Book

from .base import ProviderPage
from .http import get_json

SEARCH_URL = 'https://openlibrary.org/search.json'
SEARCH_FIELDS = ','.join([
    'key', 'title', 'author_name', 'cover_i', 'first_publish_year', 'isbn',
    'subject', 'language', 'ebook_access', 'ia', 'publisher',
])
COVER_URL = 'https://covers.openlibrary.org/b/id/{}-M.jpg'

# Open Library uses three-letter MARC language codes.
LANGUAGES = {
    'eng': 'en', 'fre': 'fr', 'ger': 'de', 'spa': 'es', 'ita': 'it', 'por': 'pt',
    'dut': 'nl', 'rus': 'ru', 'lat': 'la', 'chi': 'zh', 'jpn': 'ja', 'afr': 'af',
    'zul': 'zu', 'xho': 'xh', 'sot': 'st', 'tsn': 'tn',
}
ACCESS = {'public': ACCESS_OPEN, 'borrowable': ACCESS_BORROW}

MAX_SUBJECTS = 8
MAX_ISBNS = 5


class OpenLibraryProvider:
    """General books from Open Library, including a textbook subject filter."""

    name = 'openlibrary'
    label = 'Open Library'

    def search(self, query, *, textbooks=False, free=False, page=1, per_page=20):
        terms = [query.strip()] if query.strip() else []
        if textbooks:
            terms.insert(0, 'subject:textbooks')
        if free:
            terms.insert(0, 'public_scan_b:true')
        if not terms:
            return ProviderPage()

        data = get_json(SEARCH_URL, {
            'q': ' '.join(terms),
            'fields': SEARCH_FIELDS,
            'limit': per_page,
            'page': page,
        })
        books = [book for doc in data.get('docs', []) if (book := self.parse(doc, textbooks))]
        total = int(data.get('numFound') or 0)
        return ProviderPage(books=books, total=total, has_more=page * per_page < total)

    def parse(self, doc, textbooks=False):
        key = doc.get('key')
        title = doc.get('title')
        if not key or not title:
            return None

        subjects = doc.get('subject') or []
        publishers = doc.get('publisher') or []
        archive_ids = doc.get('ia') or []
        cover_id = doc.get('cover_i')
        access = ACCESS.get(doc.get('ebook_access'), ACCESS_INFO)

        return Book(
            provider=self.name,
            external_id=key.rsplit('/', 1)[-1],
            title=title,
            authors=tuple(doc.get('author_name') or ()),
            cover_url=COVER_URL.format(cover_id) if cover_id else '',
            year=doc.get('first_publish_year'),
            subjects=tuple(subjects[:MAX_SUBJECTS]),
            isbns=tuple((doc.get('isbn') or [])[:MAX_ISBNS]),
            languages=tuple(LANGUAGES[code] for code in doc.get('language') or [] if code in LANGUAGES),
            publisher=publishers[0] if publishers else '',
            is_textbook=textbooks or any('textbook' in subject.lower() for subject in subjects),
            access=access,
            info_url=f'https://openlibrary.org{key}',
            read_url=f'https://archive.org/details/{archive_ids[0]}' if access == ACCESS_OPEN and archive_ids else '',
        )
