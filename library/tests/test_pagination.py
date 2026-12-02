from unittest import mock

from django.test import SimpleTestCase

from library.providers.gutendex import GutendexProvider
from library.providers.openlibrary import OpenLibraryProvider
from library.tests.helpers import load_fixture

OPENLIBRARY = 'library.providers.openlibrary.get_json'
GUTENDEX = 'library.providers.gutendex.get_json'


class HasMoreTests(SimpleTestCase):
    def test_open_library_has_more_while_results_remain(self):
        payload = load_fixture('openlibrary_search')  # numFound: 19518
        with mock.patch(OPENLIBRARY, return_value=payload):
            self.assertTrue(OpenLibraryProvider().search('calculus', page=1, per_page=20).has_more)

    def test_open_library_has_no_more_on_the_last_page(self):
        payload = {**load_fixture('openlibrary_search'), 'numFound': 20}
        with mock.patch(OPENLIBRARY, return_value=payload):
            self.assertFalse(OpenLibraryProvider().search('calculus', page=1, per_page=20).has_more)

    def test_gutendex_follows_the_next_link(self):
        payload = load_fixture('gutendex_search')  # recorded with "next": null
        with mock.patch(GUTENDEX, return_value=payload):
            self.assertFalse(GutendexProvider().search('algebra').has_more)
        payload = {**payload, 'next': 'https://gutendex.com/books?page=2'}
        with mock.patch(GUTENDEX, return_value=payload):
            self.assertTrue(GutendexProvider().search('algebra').has_more)
