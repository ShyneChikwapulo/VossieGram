from unittest import mock

from django.test import SimpleTestCase

from library.providers.base import BookNotFound, ProviderError
from library.providers.gutendex import BOOKS_URL, GutendexProvider
from library.providers.openlibrary import SEARCH_URL, OpenLibraryProvider
from library.tests.helpers import load_fixture


class OpenLibraryDetailTests(SimpleTestCase):
    def setUp(self):
        self.calls = []

    def api(self, work=None, docs=None):
        def fake_get_json(url, params=None):
            self.calls.append((url, params))
            if url == SEARCH_URL:
                return {'docs': docs if docs is not None else load_fixture('openlibrary_search')['docs'][:1]}
            if isinstance(work, Exception):
                raise work
            return work if work is not None else load_fixture('openlibrary_work')

        return fake_get_json

    def detail(self, external_id='OL100903W', **kwargs):
        with mock.patch('library.providers.openlibrary.get_json', side_effect=self.api(**kwargs)):
            return OpenLibraryProvider().detail(external_id)

    def test_adds_the_description_from_the_work_record(self):
        book = self.detail()
        self.assertEqual(book.title, 'Calculus')
        self.assertTrue(book.description.startswith("James Stewart's CALCULUS texts"))
        search_url, search_params = self.calls[0]
        self.assertEqual(search_url, SEARCH_URL)
        self.assertEqual((search_params['q'], search_params['limit']), ('key:/works/OL100903W', 1))
        self.assertEqual(self.calls[1][0], 'https://openlibrary.org/works/OL100903W.json')

    def test_accepts_a_plain_string_description(self):
        self.assertEqual(self.detail(work={'description': ' Plain text '}).description, 'Plain text')

    def test_missing_description_is_empty(self):
        self.assertEqual(self.detail(work={}).description, '')

    def test_still_returns_the_book_if_the_work_lookup_fails(self):
        book = self.detail(work=ProviderError('down'))
        self.assertEqual((book.title, book.description), ('Calculus', ''))

    def test_unknown_work_is_not_found(self):
        with self.assertRaises(BookNotFound):
            self.detail(docs=[])

    def test_malformed_ids_are_rejected_before_any_request(self):
        for external_id in ('../etc', 'OL1M', 'OL12W/edit', ''):
            with self.subTest(external_id=external_id):
                with self.assertRaises(BookNotFound):
                    self.detail(external_id)
        self.assertEqual(self.calls, [])


class GutendexDetailTests(SimpleTestCase):
    def detail(self, external_id):
        with mock.patch(
            'library.providers.gutendex.get_json', return_value=load_fixture('gutendex_search')
        ) as fake:
            try:
                return GutendexProvider().detail(external_id), fake
            except BookNotFound:
                raise

    def test_finds_a_book_by_its_gutenberg_id(self):
        book, fake = self.detail('38536')
        self.assertEqual(book.title, 'A Review of Algebra')
        self.assertEqual(fake.call_args.args, (BOOKS_URL, {'ids': '38536'}))

    def test_an_id_the_source_does_not_return_is_not_found(self):
        with self.assertRaises(BookNotFound):
            self.detail('99999')

    def test_audio_only_entries_are_not_found(self):
        with self.assertRaises(BookNotFound):
            self.detail('21154')

    def test_malformed_ids_are_rejected_before_any_request(self):
        with mock.patch('library.providers.gutendex.get_json') as fake:
            for external_id in ('abc', '12,34', '1/2', '', '١٢٣'):
                with self.subTest(external_id=external_id):
                    with self.assertRaises(BookNotFound):
                        GutendexProvider().detail(external_id)
        fake.assert_not_called()
