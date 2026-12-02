from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase

from library.books import ACCESS_OPEN
from library.providers.base import BookNotFound, ProviderError
from library.providers.openstax import CATALOGUE_URL, PAGES_URL, OpenStaxProvider, plain_text
from library.tests.helpers import load_fixture

GET_JSON = 'library.providers.openstax.get_json'

# The recorded catalogue only holds the first few books, so add the one whose
# detail record was recorded. Fields follow the real catalogue entries.
ALGEBRA_TRIG_ENTRY = {
    'id': 38,
    'slug': 'books/algebra-and-trigonometry',
    'book_state': 'live',
    'title': 'Algebra and Trigonometry',
    'subjects': ['Math'],
    'subject_categories': ['College Algebra'],
    'cover_url': 'https://assets.openstax.org/oscms-prodcms/media/documents/algebra_trigonometry.svg',
    'pdf_url': 'https://assets.openstax.org/oscms-prodcms/media/documents/AlgebraAndTrigonometry-OP_1tE6R5r.pdf',
    'webview_rex_link': 'https://openstax.org/books/algebra-and-trigonometry/pages/1-introduction-to-prerequisites',
}


def catalogue_payload(extra=()):
    data = load_fixture('openstax_books')
    data['books'] = [*data['books'], *extra]
    return data


def fake_api(payload=None, detail=None):
    calls = []

    def fake_get_json(url, params=None):
        calls.append((url, params))
        if url == CATALOGUE_URL:
            return payload if payload is not None else catalogue_payload()
        if url == PAGES_URL:
            if isinstance(detail, Exception):
                raise detail
            return detail if detail is not None else load_fixture('openstax_book_detail')
        raise AssertionError(f'unexpected request to {url}')

    fake_get_json.calls = calls
    return fake_get_json


class OpenStaxBase(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)


class OpenStaxSearchTests(OpenStaxBase):
    def search(self, query='', **kwargs):
        api = fake_api()
        with mock.patch(GET_JSON, side_effect=api):
            return OpenStaxProvider().search(query, **kwargs), api

    def test_lists_the_live_books_of_the_catalogue(self):
        live = [b for b in load_fixture('openstax_books')['books'] if b['book_state'] == 'live']
        page, _ = self.search()
        self.assertEqual(page.total, len(live))
        self.assertEqual(len(page.books), len(live))

    def test_maps_a_real_catalogue_entry(self):
        book = self.search()[0].books[0]
        self.assertEqual(book.id, 'openstax:additive-manufacturing-essentials')
        self.assertEqual(book.title, 'Additive Manufacturing Essentials')
        self.assertEqual(book.authors, ('OpenStax',))
        self.assertEqual(book.publisher, 'OpenStax')
        self.assertIn('Science', book.subjects)
        self.assertIn('Business', book.subjects)
        self.assertTrue(book.cover_url.startswith('https://assets.openstax.org/'))
        self.assertTrue(book.is_textbook)
        self.assertTrue(book.is_free)
        self.assertEqual(book.access, ACCESS_OPEN)
        self.assertEqual(book.info_url, 'https://openstax.org/details/books/additive-manufacturing-essentials')
        self.assertEqual(
            book.read_url,
            'https://openstax.org/books/additive-manufacturing-essentials/pages/1-introduction',
        )
        self.assertEqual([d.label for d in book.downloads], ['PDF'])

    def test_search_matches_titles_and_subjects_case_insensitively(self):
        page, _ = self.search('ALGEBRA')
        slugs = [book.external_id for book in page.books]
        self.assertIn('algebra-1', slugs)
        self.assertNotIn('additive-manufacturing-essentials', slugs)

    def test_every_word_must_match(self):
        self.assertEqual(self.search('algebra zzzz')[0].books, [])

    def test_results_are_paged(self):
        first, _ = self.search(page=1, per_page=2)
        second, _ = self.search(page=2, per_page=2)
        self.assertEqual(len(first.books), 2)
        self.assertTrue(first.has_more)
        self.assertEqual(first.total, second.total)
        self.assertFalse({b.id for b in first.books} & {b.id for b in second.books})

    def test_the_catalogue_is_fetched_once_and_cached(self):
        api = fake_api()
        with mock.patch(GET_JSON, side_effect=api):
            OpenStaxProvider().search('algebra')
            OpenStaxProvider().search('math')
        self.assertEqual(len(api.calls), 1)

    def test_an_empty_catalogue_is_an_error_and_is_not_cached(self):
        api = fake_api({'books': []})
        with mock.patch(GET_JSON, side_effect=api):
            for _ in range(2):
                with self.assertRaises(ProviderError):
                    OpenStaxProvider().search('algebra')
        self.assertEqual(len(api.calls), 2)

    def test_entries_that_are_not_live_or_are_malformed_are_skipped(self):
        provider = OpenStaxProvider()
        entry = {'slug': 'books/x', 'title': 'X', 'book_state': 'live'}
        self.assertIsNotNone(provider.parse(entry))
        self.assertIsNone(provider.parse({**entry, 'book_state': 'coming_soon'}))
        self.assertIsNone(provider.parse({**entry, 'slug': ''}))
        self.assertIsNone(provider.parse({**entry, 'title': ''}))
        self.assertIsNone(provider.parse({**entry, 'slug': 'books/../etc'}))


class OpenStaxDetailTests(OpenStaxBase):
    def detail(self, slug='algebra-and-trigonometry', detail=None):
        api = fake_api(catalogue_payload([ALGEBRA_TRIG_ENTRY]), detail)
        with mock.patch(GET_JSON, side_effect=api):
            return OpenStaxProvider().detail(slug), api

    def test_adds_description_licence_and_isbns(self):
        book, api = self.detail()
        self.assertIn('comprehensive exploration of algebraic principles', book.description)
        self.assertNotIn('<', book.description)
        self.assertEqual(book.license, 'Creative Commons Attribution License 4.0')
        self.assertEqual(book.isbns, ('9781938168376', '9781947172104'))
        url, params = api.calls[-1]
        self.assertEqual(url, PAGES_URL)
        self.assertEqual((params['type'], params['slug']), ('books.Book', 'algebra-and-trigonometry'))

    def test_falls_back_to_the_catalogue_entry_if_the_detail_call_fails(self):
        book, _ = self.detail(detail=ProviderError('down'))
        self.assertEqual(book.title, 'Algebra and Trigonometry')
        self.assertEqual(book.description, '')

    def test_unknown_or_malformed_slugs_are_not_found(self):
        api = fake_api()
        with mock.patch(GET_JSON, side_effect=api):
            for slug in ('no-such-book', '../etc/passwd', '', 'UPPER'):
                with self.subTest(slug=slug):
                    with self.assertRaises(BookNotFound):
                        OpenStaxProvider().detail(slug)
        self.assertFalse([call for call in api.calls if call[0] == PAGES_URL])


class PlainTextTests(SimpleTestCase):
    def test_strips_markup_entities_and_extra_whitespace(self):
        self.assertEqual(plain_text('<p data-x="1">Hello <i>big</i> &amp; bold\n  world</p>'), 'Hello big & bold world')

    def test_none_becomes_an_empty_string(self):
        self.assertEqual(plain_text(None), '')
