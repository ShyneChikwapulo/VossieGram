from unittest import mock

from django.test import SimpleTestCase

from library.providers.base import BookNotFound, ProviderError
from library.providers.internetarchive import (
    METADATA_URL,
    SEARCH_URL,
    InternetArchiveProvider,
    licence_label,
)
from library.service import PROVIDERS, SOURCES
from library.tests.helpers import load_fixture

GET_JSON = 'library.providers.internetarchive.get_json'

# Real bibliographic records, as returned by the search API.
TEXTBOOK_DOC = {
    'collection': ['opentextbooklibrary', 'patron-library-collection'],
    'creator': ['Annamaria Farbizio', 'Andrew Gloag', 'Melissa Kramer', 'Anne Gloag'],
    'identifier': 'ost-math-ck_12_algebra___basic',
    'language': 'eng',
    'licenseurl': 'http://creativecommons.org/licenses/by-nc-sa/3.0/',
    'subject': ['basic', 'math', 'algebra'],
    'title': 'Algebra - Basic',
    'year': 2012,
}
CLASSIC_DOC = {
    'collection': ['gutenberg'],
    'creator': ['Hall, H. S. (Henry Sinclair), 1848-1934', 'Knight, S. R. (Samuel Ratcliffe)'],
    'identifier': 'higheralgebraseq00hall',
    'language': 'eng',
    'subject': 'Algebra',
    'title': 'Higher algebra : a sequel to elementary algebra for schools',
    'year': 1891,
}


def parse(**doc):
    return InternetArchiveProvider().parse({'identifier': 'item-1', 'title': 'A Title', **doc})


class ParseTests(SimpleTestCase):
    def test_maps_an_open_textbook(self):
        book = InternetArchiveProvider().parse(TEXTBOOK_DOC)
        self.assertEqual(book.id, 'internetarchive:ost-math-ck_12_algebra___basic')
        self.assertEqual(book.title, 'Algebra - Basic')
        self.assertEqual(book.authors, ('Annamaria Farbizio', 'Andrew Gloag', 'Melissa Kramer', 'Anne Gloag'))
        self.assertEqual((book.year, book.languages), (2012, ('en',)))
        self.assertEqual(book.subjects, ('basic', 'math', 'algebra'))
        self.assertEqual(book.license, 'CC BY-NC-SA 3.0')
        self.assertEqual(book.cover_url, 'https://archive.org/services/img/ost-math-ck_12_algebra___basic')
        self.assertEqual(book.info_url, 'https://archive.org/details/ost-math-ck_12_algebra___basic')
        self.assertEqual(book.read_url, book.info_url)
        self.assertTrue(book.is_textbook)
        self.assertTrue(book.is_free)

    def test_flips_creator_names_and_removes_life_dates(self):
        book = InternetArchiveProvider().parse(CLASSIC_DOC)
        self.assertEqual(book.authors, ('H. S. Hall', 'S. R. Knight'))
        self.assertEqual(book.subjects, ('Algebra',))  # a single value, not a list
        self.assertEqual(book.year, 1891)
        self.assertFalse(book.is_textbook)

    def test_descriptions_are_plain_text_and_the_longest_one_is_used(self):
        book = parse(description=['<p>short</p>', 'A much longer <i>description</i> of the book.'])
        self.assertEqual(book.description, 'A much longer description of the book.')

    def test_long_descriptions_are_truncated(self):
        book = parse(description='word ' * 400)
        self.assertLessEqual(len(book.description), 600)
        self.assertTrue(book.description.endswith('…'))

    def test_the_year_comes_from_year_or_date(self):
        self.assertEqual(parse(year=1999).year, 1999)
        self.assertEqual(parse(date='2005-03-01').year, 2005)
        self.assertIsNone(parse(date='unknown').year)
        self.assertIsNone(parse().year)

    def test_licence_labels(self):
        self.assertEqual(licence_label('https://creativecommons.org/licenses/by-sa/4.0/'), 'CC BY-SA 4.0')
        self.assertEqual(licence_label('https://creativecommons.org/publicdomain/zero/1.0/'), 'CC0 1.0')
        self.assertEqual(licence_label('https://creativecommons.org/publicdomain/mark/1.0/'), 'Public domain')
        self.assertEqual(licence_label(''), '')
        self.assertEqual(licence_label('http://example.com/terms'), '')

    def test_unusable_entries_are_skipped(self):
        provider = InternetArchiveProvider()
        self.assertIsNone(provider.parse({'title': 'No identifier'}))
        self.assertIsNone(provider.parse({'identifier': 'no-title'}))
        for identifier in ('../x', 'a b', '/etc'):
            with self.subTest(identifier=identifier):
                self.assertIsNone(provider.parse({'identifier': identifier, 'title': 'T'}))


class SearchTests(SimpleTestCase):
    def run_search(self, query='algebra', fixture='internetarchive_search', **kwargs):
        with mock.patch(GET_JSON, return_value=load_fixture(fixture)) as fake:
            page = InternetArchiveProvider().search(query, **kwargs)
        params = fake.call_args.args[1]
        return page, fake, params, dict(params)

    def test_only_openly_available_items_are_requested(self):
        _, fake, _, params = self.run_search()
        self.assertEqual(fake.call_args.args[0], SEARCH_URL)
        self.assertEqual(
            params['q'],
            '(title:(algebra) OR subject:(algebra)) AND '
            'mediatype:texts AND NOT access-restricted-item:true AND '
            '(collection:(opentextbooklibrary OR gutenberg) OR '
            'licenseurl:(*creativecommons.org* OR *publicdomain*))',
        )

    def test_textbook_searches_use_the_open_textbook_collection(self):
        _, _, _, params = self.run_search(textbooks=True)
        self.assertEqual(
            params['q'],
            '(title:(algebra) OR subject:(algebra)) AND '
            'mediatype:texts AND NOT access-restricted-item:true AND collection:opentextbooklibrary',
        )

    def test_user_input_is_reduced_to_plain_words(self):
        _, _, _, params = self.run_search('algebra AND (x:y) NOT "z"')
        self.assertTrue(params['q'].startswith('(title:(algebra AND x AND y AND z) OR subject:(algebra AND x AND y AND z)) AND '))

    def test_a_blank_query_browses_the_open_collections(self):
        _, _, _, params = self.run_search('   ')
        self.assertTrue(params['q'].startswith('mediatype:texts AND '))
        self.assertNotIn('title:(', params['q'])

    def test_paging_sorting_and_fields(self):
        _, _, params, _ = self.run_search(page=2, per_page=10)
        for expected in [('rows', 10), ('page', 2), ('output', 'json'), ('sort[]', 'downloads desc'),
                         ('fl[]', 'identifier'), ('fl[]', 'licenseurl')]:
            self.assertIn(expected, params)

    def test_the_recorded_response_maps_cleanly(self):
        page, _, _, _ = self.run_search()
        self.assertEqual(page.total, load_fixture('internetarchive_search')['response']['numFound'])
        self.assertTrue(page.books)
        for book in page.books:
            with self.subTest(book=book.id):
                self.assertTrue(book.is_free)
                self.assertTrue(book.cover_url.startswith('https://archive.org/services/img/'))
                self.assertNotIn('<', book.description)
                self.assertTrue(book.license or book.provider)

    def test_more_pages_are_reported_while_results_remain(self):
        for found, expected in ((21, True), (20, False)):
            with self.subTest(found=found):
                with mock.patch(GET_JSON, return_value={'response': {'numFound': found, 'docs': []}}):
                    page = InternetArchiveProvider().search('x', page=1, per_page=20)
                self.assertEqual(page.has_more, expected)

    def test_source_failures_propagate(self):
        with mock.patch(GET_JSON, side_effect=ProviderError('down')):
            with self.assertRaises(ProviderError):
                InternetArchiveProvider().search('x')


class DetailTests(SimpleTestCase):
    META = {
        **TEXTBOOK_DOC,
        'description': ['Full description. ' * 60],
        'isbn': ['9781', '9782'],
        'publisher': 'CK-12',
    }
    FILES = [
        {'name': 'Algebra Basic.pdf', 'format': 'Text PDF', 'source': 'original'},
        {'name': 'algebra_basic.epub', 'format': 'EPUB', 'source': 'derivative'},
        {'name': 'algebra_basic_djvu.txt', 'format': 'DjVuTXT', 'source': 'derivative'},
        {'name': 'algebra_meta.xml', 'format': 'Metadata', 'source': 'original'},
    ]

    def detail(self, identifier='ost-math-ck_12_algebra___basic', payload=None):
        payload = {'metadata': self.META, 'files': self.FILES} if payload is None else payload
        with mock.patch(GET_JSON, return_value=payload) as fake:
            return InternetArchiveProvider().detail(identifier), fake

    def test_adds_downloads_isbns_and_the_full_description(self):
        book, fake = self.detail()
        self.assertEqual(fake.call_args.args[0], METADATA_URL.format('ost-math-ck_12_algebra___basic'))
        self.assertEqual([d.label for d in book.downloads], ['PDF', 'EPUB', 'Plain text'])
        self.assertEqual(
            book.downloads[0].url,
            'https://archive.org/download/ost-math-ck_12_algebra___basic/Algebra%20Basic.pdf',
        )
        self.assertEqual(book.isbns, ('9781', '9782'))
        self.assertEqual(book.publisher, 'CK-12')
        self.assertGreater(len(book.description), 600)

    def test_items_outside_the_open_collections_are_not_found(self):
        mirrored = {**self.META, 'collection': ['pdfymirrors'], 'licenseurl': ''}
        with self.assertRaises(BookNotFound):
            self.detail(payload={'metadata': mirrored, 'files': self.FILES})

    def test_restricted_items_are_not_found(self):
        restricted = {**self.META, 'access-restricted-item': 'true'}
        with self.assertRaises(BookNotFound):
            self.detail(payload={'metadata': restricted, 'files': self.FILES})

    def test_unknown_items_are_not_found(self):
        for payload in ({}, {'metadata': {}}):
            with self.subTest(payload=payload):
                with self.assertRaises(BookNotFound):
                    self.detail(payload=payload)

    def test_malformed_ids_are_rejected_before_any_request(self):
        with mock.patch(GET_JSON) as fake:
            for identifier in ('../etc', 'a b', '', '/x'):
                with self.subTest(identifier=identifier):
                    with self.assertRaises(BookNotFound):
                        InternetArchiveProvider().detail(identifier)
        fake.assert_not_called()


class WiringTests(SimpleTestCase):
    def test_every_configured_source_has_a_provider(self):
        for kind, names in SOURCES.items():
            for name in names:
                with self.subTest(kind=kind, name=name):
                    self.assertIn(name, PROVIDERS)

    def test_the_internet_archive_takes_part_in_every_kind_of_search(self):
        for kind, names in SOURCES.items():
            with self.subTest(kind=kind):
                self.assertIn('internetarchive', names)
