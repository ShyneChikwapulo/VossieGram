import io
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase

from library.books import Book
from library.providers.base import BookNotFound, ProviderError, ProviderPage
from library.service import PROVIDERS


class Source:
    def __init__(self, name, books=1, search_error=None, detail_error=None):
        self.name = name
        self.books = [Book(provider=name, external_id=str(i), title='A Book') for i in range(books)]
        self.search_error = search_error
        self.detail_error = detail_error

    def search(self, query, **kwargs):
        if self.search_error:
            raise self.search_error
        return ProviderPage(books=self.books, total=len(self.books))

    def detail(self, external_id):
        if self.detail_error:
            raise self.detail_error
        return Book(provider=self.name, external_id=external_id, title='A Book', description='desc')


class BooksSmokeCommandTests(SimpleTestCase):
    def run_command(self, **sources):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(PROVIDERS, sources, clear=True):
            try:
                call_command('books_smoke', stdout=out, stderr=err)
            except CommandError:
                return out.getvalue(), err.getvalue(), True
        return out.getvalue(), err.getvalue(), False

    def test_reports_a_search_and_a_detail_lookup_per_source(self):
        out, _, failed = self.run_command(a=Source('a'), b=Source('b'))
        self.assertFalse(failed)
        for name in ('a', 'b'):
            self.assertIn(f'ok    {name}: search', out)
            self.assertIn(f'ok    {name}: detail', out)

    def test_a_failing_search_fails_the_command(self):
        out, err, failed = self.run_command(a=Source('a'), b=Source('b', search_error=ProviderError('down')))
        self.assertTrue(failed)
        self.assertIn('FAIL  b', err)
        self.assertIn('ok    a: search', out)

    def test_a_search_with_no_results_counts_as_a_failure(self):
        _, err, failed = self.run_command(a=Source('a', books=0))
        self.assertTrue(failed)
        self.assertIn('FAIL  a', err)

    def test_a_detail_lookup_that_cannot_find_the_book_counts_as_a_failure(self):
        _, err, failed = self.run_command(a=Source('a', detail_error=BookNotFound('0')))
        self.assertTrue(failed)
        self.assertIn('FAIL  a', err)
