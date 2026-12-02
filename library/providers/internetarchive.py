import re
from dataclasses import replace
from urllib.parse import quote

from library.books import ACCESS_OPEN, Book, Download

from .base import BookNotFound, ProviderPage
from .http import get_json
from .text import as_list, display_name, first, iso_languages, plain_text, truncate

SEARCH_URL = 'https://archive.org/advancedsearch.php'
METADATA_URL = 'https://archive.org/metadata/{}'
DOWNLOAD_URL = 'https://archive.org/download/{}/{}'
THUMBNAIL_URL = 'https://archive.org/services/img/{}'
DETAILS_URL = 'https://archive.org/details/{}'

SEARCH_FIELDS = (
    'identifier', 'title', 'creator', 'year', 'description', 'language',
    'subject', 'licenseurl', 'collection',
)

# The Archive holds everything, including mirrors of copyrighted books, so only
# items that are clearly open are offered: the open textbook library, the
# Gutenberg mirror, or anything with an explicit Creative Commons or public
# domain licence. Lending-only (restricted) items are always excluded.
OPEN_COLLECTIONS = ('opentextbooklibrary', 'gutenberg')
TEXTBOOK_COLLECTION = 'opentextbooklibrary'
OPEN_FILTER = (
    'mediatype:texts AND NOT access-restricted-item:true AND '
    '(collection:(opentextbooklibrary OR gutenberg) OR '
    'licenseurl:(*creativecommons.org* OR *publicdomain*))'
)
TEXTBOOK_FILTER = (
    'mediatype:texts AND NOT access-restricted-item:true AND collection:opentextbooklibrary'
)

OPERATORS = {'AND', 'OR', 'NOT', 'TO'}
IDENTIFIER = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]*')
LIFE_DATES = re.compile(r',?\s*\d{3,4}\s*-\s*(?:\d{3,4})?\s*$')
CC_LICENCE = re.compile(r'creativecommons\.org/licenses/([a-z-]+)/([\d.]+)')
YEAR = re.compile(r'\d{4}')

# (file format on the Archive, label offered to the reader), in display order.
DOWNLOAD_FORMATS = (('Text PDF', 'PDF'), ('EPUB', 'EPUB'), ('DjVuTXT', 'Plain text'))

DESCRIPTION_LIMIT = 600
MAX_SUBJECTS = 8
MAX_ISBNS = 5


def text_clause(query):
    """Match the words in titles and subjects, never in full text.

    Only plain words are passed on, so the user cannot inject search syntax.
    """
    words = [word for word in re.findall(r'\w+', query) if word.upper() not in OPERATORS]
    if not words:
        return ''
    joined = ' AND '.join(words)
    return f'(title:({joined}) OR subject:({joined}))'


def licence_label(url):
    match = CC_LICENCE.search(url or '')
    if match:
        return f'CC {match.group(1).upper()} {match.group(2)}'
    if 'creativecommons.org/publicdomain/zero' in (url or ''):
        return 'CC0 1.0'
    if 'publicdomain' in (url or ''):
        return 'Public domain'
    return ''


def is_open_item(collections, licence_url):
    return bool(set(collections) & set(OPEN_COLLECTIONS)) or bool(licence_label(licence_url))


class InternetArchiveProvider:
    """Open textbooks and openly licensed or public-domain books from the Internet Archive."""

    name = 'internetarchive'
    label = 'Internet Archive'

    def search(self, query, *, textbooks=False, free=False, page=1, per_page=20):
        clauses = [text_clause(query), TEXTBOOK_FILTER if textbooks else OPEN_FILTER]
        params = [
            ('q', ' AND '.join(clause for clause in clauses if clause)),
            *[('fl[]', field) for field in SEARCH_FIELDS],
            ('sort[]', 'downloads desc'),
            ('rows', per_page),
            ('page', page),
            ('output', 'json'),
        ]
        response = get_json(SEARCH_URL, params).get('response') or {}
        books = [book for doc in response.get('docs', []) if (book := self.parse(doc))]
        total = int(response.get('numFound') or 0)
        return ProviderPage(books=books, total=total, has_more=page * per_page < total)

    def parse(self, doc, description_limit=DESCRIPTION_LIMIT):
        identifier = first(doc.get('identifier'))
        title = plain_text(first(doc.get('title')))
        if not title or not IDENTIFIER.fullmatch(identifier):
            return None

        collections = as_list(doc.get('collection'))
        subjects = as_list(doc.get('subject'))
        description = max((plain_text(text) for text in as_list(doc.get('description'))), key=len, default='')
        if description_limit:
            description = truncate(description, description_limit)
        year = YEAR.search(first(doc.get('year')) or first(doc.get('date')))
        details_url = DETAILS_URL.format(identifier)

        return Book(
            provider=self.name,
            external_id=identifier,
            title=title,
            authors=tuple(display_name(LIFE_DATES.sub('', name)) for name in as_list(doc.get('creator'))),
            description=description,
            cover_url=THUMBNAIL_URL.format(identifier),
            year=int(year.group()) if year else None,
            subjects=tuple(subjects[:MAX_SUBJECTS]),
            languages=iso_languages(doc.get('language')),
            publisher=first(doc.get('publisher')),
            license=licence_label(first(doc.get('licenseurl'))),
            is_textbook=TEXTBOOK_COLLECTION in collections
            or any('textbook' in subject.lower() for subject in subjects),
            access=ACCESS_OPEN,
            info_url=details_url,
            read_url=details_url,
        )

    def detail(self, external_id):
        """Full record from the metadata API, with the same curation as search."""
        if not IDENTIFIER.fullmatch(external_id):
            raise BookNotFound(external_id)

        data = get_json(METADATA_URL.format(external_id))
        meta = data.get('metadata') or {}
        if not meta or str(meta.get('access-restricted-item', '')).lower() == 'true':
            raise BookNotFound(external_id)
        if not is_open_item(as_list(meta.get('collection')), first(meta.get('licenseurl'))):
            raise BookNotFound(external_id)

        book = self.parse(meta, description_limit=None)
        if book is None:
            raise BookNotFound(external_id)
        return replace(
            book,
            downloads=self.downloads(book.external_id, data.get('files') or []),
            isbns=tuple(as_list(meta.get('isbn'))[:MAX_ISBNS]),
        )

    @staticmethod
    def downloads(identifier, files):
        result = []
        for file_format, label in DOWNLOAD_FORMATS:
            name = next((f['name'] for f in files if f.get('format') == file_format and f.get('name')), None)
            if name:
                result.append(Download(label, DOWNLOAD_URL.format(identifier, quote(name))))
        return tuple(result)
