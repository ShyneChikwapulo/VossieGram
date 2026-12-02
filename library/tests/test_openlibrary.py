from unittest import mock

from django.test import SimpleTestCase

from library.books import ACCESS_BORROW, ACCESS_INFO, ACCESS_OPEN
from library.providers.base import ProviderError
from library.providers.openlibrary import OpenLibraryProvider
from library.tests.helpers import load_fixture

GET_JSON = 'library.providers.openlibrary.get_json'


class OpenLibrarySearchTests(SimpleTestCase):
    def run_search(self, fixture, query='calculus', **kwargs):
        with mock.patch(GET_JSON, return_value=load_fixture(fixture)) as fake:
            page = OpenLibraryProvider().search(query, **kwargs)
        return page, fake

    def test_maps_a_real_search_response_into_books(self):
        page, _ = self.run_search('openlibrary_search')
        self.assertEqual(page.total, 19518)
        book = page.books[0]
        self.assertEqual(book.id, 'openlibrary:OL100903W')
        self.assertEqual(book.title, 'Calculus')
        self.assertEqual(book.authors, ('James Stewart',))
        self.assertEqual(book.cover_url, 'https://covers.openlibrary.org/b/id/364094-M.jpg')
        self.assertEqual(book.year, 1986)
        self.assertEqual(book.languages, ('en',))
        self.assertEqual(book.publisher, 'Wadsworth Pub Co')
        self.assertEqual(book.info_url, 'https://openlibrary.org/works/OL100903W')
        self.assertIn('9780840058188', book.isbns)
        self.assertEqual(book.access, ACCESS_INFO)  # recorded as "printdisabled": not freely readable
        self.assertEqual(book.read_url, '')

    def test_textbook_search_filters_by_subject_and_flags_results(self):
        page, fake = self.run_search('openlibrary_textbooks', textbooks=True)
        self.assertEqual(page.total, 478)
        self.assertEqual(fake.call_args.args[1]['q'], 'subject:textbooks calculus')
        self.assertTrue(all(book.is_textbook for book in page.books))

    def test_request_asks_for_only_the_fields_we_use(self):
        _, fake = self.run_search('openlibrary_search', page=2, per_page=10)
        self.assertEqual(fake.call_args.args[0], 'https://openlibrary.org/search.json')
        params = fake.call_args.args[1]
        self.assertEqual((params['page'], params['limit']), (2, 10))
        self.assertIn('cover_i', params['fields'])
        self.assertNotIn('*', params['fields'])

    def test_free_search_asks_for_public_scans(self):
        _, fake = self.run_search('openlibrary_search', free=True)
        self.assertEqual(fake.call_args.args[1]['q'], 'public_scan_b:true calculus')

    def test_blank_query_without_filters_makes_no_request(self):
        with mock.patch(GET_JSON) as fake:
            page = OpenLibraryProvider().search('   ')
        fake.assert_not_called()
        self.assertEqual((page.books, page.total), ([], 0))

    def test_blank_query_with_the_textbook_filter_browses_textbooks(self):
        _, fake = self.run_search('openlibrary_textbooks', query='', textbooks=True)
        self.assertEqual(fake.call_args.args[1]['q'], 'subject:textbooks')

    def test_source_failures_propagate(self):
        with mock.patch(GET_JSON, side_effect=ProviderError('down')):
            with self.assertRaises(ProviderError):
                OpenLibraryProvider().search('calculus')


class OpenLibraryParseTests(SimpleTestCase):
    def parse(self, **doc):
        return OpenLibraryProvider().parse({'key': '/works/OL1W', 'title': 'A Title', **doc})

    def test_public_scans_are_open_access_with_a_read_link(self):
        book = self.parse(ebook_access='public', ia=['somebook00auth'])
        self.assertEqual(book.access, ACCESS_OPEN)
        self.assertEqual(book.read_url, 'https://archive.org/details/somebook00auth')
        self.assertTrue(book.is_free)

    def test_borrowable_books_are_marked_for_lending(self):
        book = self.parse(ebook_access='borrowable', ia=['x'])
        self.assertEqual(book.access, ACCESS_BORROW)
        self.assertEqual(book.read_url, '')

    def test_textbook_subject_flags_the_book(self):
        self.assertTrue(self.parse(subject=['Calculus', 'Textbooks']).is_textbook)
        self.assertFalse(self.parse(subject=['Calculus']).is_textbook)

    def test_missing_optional_fields_use_defaults(self):
        book = self.parse()
        self.assertEqual((book.authors, book.cover_url, book.year, book.languages), ((), '', None, ()))

    def test_unknown_language_codes_are_dropped(self):
        self.assertEqual(self.parse(language=['eng', 'zzz', 'afr']).languages, ('en', 'af'))

    def test_entries_without_a_key_or_title_are_skipped(self):
        provider = OpenLibraryProvider()
        self.assertIsNone(provider.parse({'title': 'No key'}))
        self.assertIsNone(provider.parse({'key': '/works/OL1W'}))
