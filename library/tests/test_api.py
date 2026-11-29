import json
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from library.books import Book
from library.providers.base import BookNotFound, ProviderError
from library.service import SearchResult


def make_book(external_id='1'):
    return Book(provider='openstax', external_id=external_id, title=f'Book {external_id}')


class ApiTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.user = User.objects.create_user('reader', password='pass12345!')
        self.client.force_login(self.user)

    def payload(self, response):
        return json.loads(response.content)


class SearchApiTests(ApiTestCase):
    url = '/api/books/search'

    def test_returns_the_normalised_results(self):
        result = SearchResult(
            books=[make_book('a'), make_book('b')], total=42, page=2, has_more=True, failed=['Gutendex']
        )
        with mock.patch('library.views.search_books', return_value=result) as fake:
            response = self.client.get(self.url, {'q': '  algebra  ', 'kind': 'textbooks', 'page': 2})
        self.assertEqual(response.status_code, 200)
        data = self.payload(response)
        self.assertEqual((data['query'], data['kind'], data['page']), ('algebra', 'textbooks', 2))
        self.assertEqual((data['total'], data['has_more']), (42, True))
        self.assertEqual(data['unavailable'], ['Gutendex'])
        self.assertEqual([b['id'] for b in data['results']], ['openstax:a', 'openstax:b'])
        self.assertTrue(data['results'][0]['is_free'] is False)
        fake.assert_called_once_with('algebra', kind='textbooks', page=2, per_page=20)

    def test_all_parameters_are_optional(self):
        with mock.patch('library.views.search_books', return_value=SearchResult()) as fake:
            response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        fake.assert_called_once_with('', kind='all', page=1, per_page=20)

    def test_invalid_parameters_are_rejected_before_any_search(self):
        bad_requests = [
            {'page': '0'}, {'page': 'abc'}, {'page': '51'}, {'kind': 'bogus'}, {'q': 'x' * 201},
        ]
        with mock.patch('library.views.search_books') as fake:
            for params in bad_requests:
                with self.subTest(params=params):
                    response = self.client.get(self.url, params)
                    self.assertEqual(response.status_code, 400)
                    self.assertIn('error', self.payload(response))
        fake.assert_not_called()

    def test_only_get_is_allowed(self):
        self.assertEqual(self.client.post(self.url).status_code, 405)


class DetailApiTests(ApiTestCase):
    url = '/api/books/openstax/algebra-1'

    def test_returns_the_full_record(self):
        with mock.patch('library.views.get_book', return_value=make_book('algebra-1')) as fake:
            response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.payload(response)['book']['id'], 'openstax:algebra-1')
        fake.assert_called_once_with('openstax', 'algebra-1')

    def test_unknown_books_are_404(self):
        with mock.patch('library.views.get_book', side_effect=BookNotFound('x')):
            response = self.client.get(self.url)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.payload(response)['error'], 'not_found')

    def test_unreachable_sources_are_502(self):
        with mock.patch('library.views.get_book', side_effect=ProviderError('down')):
            response = self.client.get(self.url)
        self.assertEqual(response.status_code, 502)
        self.assertEqual(self.payload(response)['error'], 'source_unavailable')


class ApiAccessTests(ApiTestCase):
    def test_signed_out_requests_get_a_json_401(self):
        self.client.logout()
        for url in ('/api/books/search', '/api/books/openstax/algebra-1'):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(self.payload(response)['error'], 'authentication_required')

    @override_settings(BOOKS_API_RATE_LIMIT=2, BOOKS_API_RATE_WINDOW=60)
    def test_requests_over_the_limit_get_429_with_retry_after(self):
        with mock.patch('library.views.time.time', return_value=1_000_000), \
                mock.patch('library.views.search_books', return_value=SearchResult()):
            statuses = [self.client.get('/api/books/search').status_code for _ in range(3)]
            blocked = self.client.get('/api/books/search')
        self.assertEqual(statuses, [200, 200, 429])
        self.assertEqual(blocked['Retry-After'], '20')  # 60 - (1_000_000 % 60)
        self.assertEqual(self.payload(blocked)['error'], 'rate_limited')

    @override_settings(BOOKS_API_RATE_LIMIT=1, BOOKS_API_RATE_WINDOW=60)
    def test_each_user_has_their_own_allowance(self):
        other = User.objects.create_user('other', password='pass12345!')
        with mock.patch('library.views.time.time', return_value=1_000_000), \
                mock.patch('library.views.search_books', return_value=SearchResult()):
            self.assertEqual(self.client.get('/api/books/search').status_code, 200)
            self.assertEqual(self.client.get('/api/books/search').status_code, 429)
            self.client.force_login(other)
            self.assertEqual(self.client.get('/api/books/search').status_code, 200)
