from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase

from library.books import ACCESS_BORROW, ACCESS_OPEN, Book, Download
from library.providers.base import BookNotFound, ProviderError
from library.service import SearchResult


def make_book(external_id='algebra-1', **extra):
    values = dict(
        provider='openstax',
        external_id=external_id,
        title='Algebra 1',
        authors=('OpenStax',),
        access=ACCESS_OPEN,
        is_textbook=True,
        cover_url='https://assets.example.org/cover.svg',
    )
    values.update(extra)
    return Book(**values)


class PageTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.user = User.objects.create_user('reader', password='pass12345!')
        self.client.force_login(self.user)


class LibraryPageTests(PageTestCase):
    url = '/library/'

    def get(self, result=None, **params):
        result = result if result is not None else SearchResult(books=[make_book()])
        with mock.patch('library.views.search_books', return_value=result) as fake:
            response = self.client.get(self.url, params)
        return response, fake

    def test_signed_out_users_are_sent_to_the_login_page(self):
        self.client.logout()
        response = self.client.get(self.url)
        self.assertRedirects(response, '/login-or-register?next=/library/', fetch_redirect_response=False)

    def test_books_are_cards_that_link_to_their_page(self):
        response, _ = self.get()
        self.assertTemplateUsed(response, 'library/index.html')
        self.assertContains(response, 'Algebra 1')
        self.assertContains(response, 'href="/library/openstax/algebra-1"')
        self.assertContains(response, 'OpenStax')
        self.assertContains(response, '>Free<')
        self.assertContains(response, '>Textbook<')

    def test_borrowable_books_are_labelled_as_such(self):
        response, _ = self.get(SearchResult(books=[make_book(access=ACCESS_BORROW, is_textbook=False)]))
        self.assertContains(response, '>Borrow<')
        self.assertNotContains(response, '>Free<')

    def test_browsing_without_a_query_works(self):
        _, fake = self.get()
        fake.assert_called_once_with('', kind='all', page=1, per_page=20)

    def test_search_parameters_are_passed_on_and_sanitised(self):
        _, fake = self.get(q='  algebra  ', kind='textbooks', page='2')
        fake.assert_called_once_with('algebra', kind='textbooks', page=2, per_page=20)
        for params, expected in (
            ({'kind': 'bogus', 'page': 'abc'}, ('all', 1)),
            ({'page': '0'}, ('all', 1)),
            ({'page': '999'}, ('all', 50)),
        ):
            with self.subTest(params=params):
                _, fake = self.get(**params)
                self.assertEqual((fake.call_args.kwargs['kind'], fake.call_args.kwargs['page']), expected)

    def test_the_active_tab_is_marked_and_tabs_keep_the_query(self):
        response, _ = self.get(q='algebra', kind='textbooks')
        html = response.content.decode()
        self.assertRegex(html, r'href="[^"]*"\s+aria-current="page"[^>]*>\s*Textbooks')
        self.assertNotRegex(html, r'aria-current="page"[^>]*>\s*All books')
        self.assertContains(response, 'href="/library/?q=algebra&amp;kind=free"')

    def test_the_search_box_keeps_the_query_and_kind(self):
        response, _ = self.get(q='algebra', kind='free')
        self.assertContains(response, 'value="algebra"')
        self.assertContains(response, 'name="kind" value="free"')

    def test_unreachable_sources_are_named(self):
        response, _ = self.get(SearchResult(books=[make_book()], failed=['Project Gutenberg', 'Internet Archive']))
        self.assertContains(response, 'results may be incomplete')
        self.assertContains(response, 'Project Gutenberg, Internet Archive')

    def test_no_matches_says_so(self):
        response, _ = self.get(SearchResult(), q='zzz')
        self.assertContains(response, 'No books found')

    def test_an_empty_library_without_a_query_suggests_trying_again(self):
        response, _ = self.get(SearchResult())
        self.assertContains(response, 'try again')

    def test_pagination_links_keep_the_search(self):
        response, _ = self.get(SearchResult(books=[make_book()], page=2, has_more=True), q='x', page='2')
        self.assertContains(response, 'href="/library/?q=x&amp;kind=all"')  # previous: page 1 has no page parameter
        self.assertContains(response, 'href="/library/?q=x&amp;kind=all&amp;page=3"')

    def test_the_first_page_has_no_previous_link_and_the_last_has_no_next_link(self):
        response, _ = self.get(SearchResult(books=[make_book()], page=1, has_more=False))
        self.assertNotContains(response, 'rel="prev"')
        self.assertNotContains(response, 'rel="next"')

    def test_titles_and_authors_are_escaped(self):
        book = make_book(title='<script>alert(1)</script>', authors=('<b>Eve</b>',))
        response, _ = self.get(SearchResult(books=[book]))
        self.assertNotContains(response, '<script>alert(1)</script>')
        self.assertContains(response, '&lt;script&gt;alert(1)&lt;/script&gt;')
        self.assertNotContains(response, '<b>Eve</b>')

    def test_unsafe_cover_urls_are_not_rendered(self):
        response, _ = self.get(SearchResult(books=[make_book(cover_url='javascript:alert(1)')]))
        self.assertNotContains(response, 'javascript:')

    def test_the_sources_are_credited(self):
        response, _ = self.get()
        for name in ('OpenStax', 'Internet Archive', 'Open Library', 'Project Gutenberg'):
            self.assertContains(response, name)


class BookPageTests(PageTestCase):
    url = '/library/openstax/algebra-1'

    def get(self, book=None, error=None, url=None):
        with mock.patch('library.views.get_book', return_value=book or make_book(), side_effect=error) as fake:
            response = self.client.get(url or self.url)
        return response, fake

    def test_signed_out_users_are_sent_to_the_login_page(self):
        self.client.logout()
        response = self.client.get(self.url)
        self.assertRedirects(
            response, '/login-or-register?next=/library/openstax/algebra-1', fetch_redirect_response=False
        )

    def test_the_book_is_looked_up_from_the_url(self):
        response, fake = self.get()
        self.assertTemplateUsed(response, 'library/book.html')
        fake.assert_called_once_with('openstax', 'algebra-1')

    def test_shows_the_details(self):
        book = make_book(
            description='A friendly introduction.',
            year=2020,
            publisher='OpenStax',
            languages=('en',),
            license='Creative Commons Attribution License 4.0',
            isbns=('9781938168376',),
            subjects=('Math', 'Algebra'),
        )
        response, _ = self.get(book)
        for text in ('Algebra 1', 'A friendly introduction.', '2020', 'EN', '9781938168376',
                     'Creative Commons Attribution License 4.0', 'Algebra'):
            with self.subTest(text=text):
                self.assertContains(response, text)

    def test_offers_reading_and_downloading_with_safe_external_links(self):
        book = make_book(
            read_url='https://openstax.org/books/algebra-1/pages/1',
            info_url='https://openstax.org/details/books/algebra-1',
            downloads=(Download('PDF', 'https://assets.example.org/algebra.pdf'),),
        )
        response, _ = self.get(book)
        self.assertContains(response, 'href="https://openstax.org/books/algebra-1/pages/1"')
        self.assertContains(response, 'Download PDF')
        self.assertContains(response, 'View at OpenStax')
        self.assertContains(response, 'target="_blank" rel="noopener noreferrer"', count=3)

    def test_unsafe_links_are_not_rendered(self):
        book = make_book(
            read_url='javascript:alert(1)',
            info_url='data:text/html,x',
            downloads=(Download('PDF', 'javascript:alert(2)'),),
        )
        response, _ = self.get(book)
        self.assertNotContains(response, 'javascript:')
        self.assertNotContains(response, 'data:text')
        self.assertNotContains(response, 'Read online')

    def test_borrowable_books_explain_how_to_borrow(self):
        response, _ = self.get(make_book(provider='openlibrary', access=ACCESS_BORROW))
        self.assertContains(response, 'free account at Open Library')

    def test_descriptions_are_escaped_and_missing_ones_have_a_fallback(self):
        response, _ = self.get(make_book(description='<script>alert(1)</script>'))
        self.assertNotContains(response, '<script>alert(1)</script>')
        response, _ = self.get(make_book(description=''))
        self.assertContains(response, 'No description is available')

    def test_unknown_books_are_404(self):
        response, _ = self.get(error=BookNotFound('x'))
        self.assertEqual(response.status_code, 404)

    def test_unreachable_sources_show_a_helpful_page(self):
        response, _ = self.get(error=ProviderError('down'))
        self.assertEqual(response.status_code, 502)
        self.assertContains(response, 'OpenStax could not be reached', status_code=502)
