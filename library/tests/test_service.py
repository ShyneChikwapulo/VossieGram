from django.core.cache import cache
from django.test import SimpleTestCase

from library.books import ACCESS_BORROW, ACCESS_INFO, ACCESS_OPEN, Book
from library.providers.base import BookNotFound, ProviderError, ProviderPage
from library.service import dedupe, down_key, get_book, search_books


def make_book(provider, external_id, title=None, authors=(), access=ACCESS_INFO, isbns=(), **extra):
    return Book(
        provider=provider,
        external_id=external_id,
        title=title or f'Title {external_id}',
        authors=authors,
        access=access,
        isbns=isbns,
        **extra,
    )


class FakeProvider:
    def __init__(self, name, books=(), total=None, has_more=False, error=None, detail=None):
        self.name = name
        self.label = name.title()
        self.books = list(books)
        self.total = len(self.books) if total is None else total
        self.has_more = has_more
        self.error = error
        self.detail_result = detail
        self.calls = []

    def search(self, query, **kwargs):
        self.calls.append((query, kwargs))
        if self.error:
            raise self.error
        return ProviderPage(books=self.books, total=self.total, has_more=self.has_more)

    def detail(self, external_id):
        self.calls.append(('detail', external_id))
        if isinstance(self.detail_result, Exception):
            raise self.detail_result
        return self.detail_result


def make_providers(**overrides):
    providers = {name: FakeProvider(name) for name in ('openstax', 'openlibrary', 'gutendex')}
    providers.update(overrides)
    return providers


class ServiceTestCase(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def ids(self, result):
        return [book.external_id for book in result.books]


class SearchBooksTests(ServiceTestCase):
    def test_results_are_interleaved_in_priority_order(self):
        providers = make_providers(
            openstax=FakeProvider('openstax', [make_book('openstax', 'a1'), make_book('openstax', 'a2')]),
            openlibrary=FakeProvider('openlibrary', [make_book('openlibrary', 'b1')]),
            gutendex=FakeProvider('gutendex', [make_book('gutendex', f'c{i}') for i in (1, 2, 3)]),
        )
        result = search_books('x', providers=providers)
        self.assertEqual(self.ids(result), ['a1', 'b1', 'c1', 'a2', 'c2', 'c3'])

    def test_sources_receive_the_query_page_and_size(self):
        providers = make_providers()
        search_books('  Calculus   Basics ', kind='free', page=2, per_page=10, providers=providers)
        query, kwargs = providers['gutendex'].calls[0]
        self.assertEqual(query, 'Calculus Basics')
        self.assertEqual(kwargs, {'textbooks': False, 'free': True, 'page': 2, 'per_page': 10})

    def test_textbook_searches_skip_gutenberg_and_set_the_filter(self):
        providers = make_providers()
        search_books('x', kind='textbooks', providers=providers)
        self.assertEqual(providers['gutendex'].calls, [])
        self.assertTrue(providers['openlibrary'].calls[0][1]['textbooks'])
        self.assertEqual(len(providers['openstax'].calls), 1)

    def test_free_searches_ask_every_source(self):
        providers = make_providers()
        search_books('x', kind='free', providers=providers)
        self.assertTrue(all(len(p.calls) == 1 for p in providers.values()))

    def test_unknown_kinds_fall_back_to_all_books(self):
        providers = make_providers()
        search_books('x', kind='bogus', providers=providers)
        self.assertEqual(len(providers['gutendex'].calls), 1)
        self.assertFalse(providers['gutendex'].calls[0][1]['free'])

    def test_page_numbers_below_one_are_clamped(self):
        providers = make_providers()
        result = search_books('x', page=0, providers=providers)
        self.assertEqual(result.page, 1)
        self.assertEqual(providers['openstax'].calls[0][1]['page'], 1)

    def test_totals_add_up_and_more_pages_are_reported(self):
        providers = make_providers(
            openstax=FakeProvider('openstax', total=10),
            openlibrary=FakeProvider('openlibrary', total=5, has_more=True),
        )
        result = search_books('x', providers=providers)
        self.assertEqual(result.total, 15)
        self.assertTrue(result.has_more)

    def test_failing_sources_are_reported_and_the_rest_still_answer(self):
        providers = make_providers(
            openstax=FakeProvider('openstax', [make_book('openstax', 'a1')]),
            openlibrary=FakeProvider('openlibrary', error=ProviderError('down')),
            gutendex=FakeProvider('gutendex', error=RuntimeError('bug')),
        )
        with self.assertLogs('library.service', level='WARNING'):
            result = search_books('x', providers=providers)
        self.assertEqual(self.ids(result), ['a1'])
        self.assertEqual(result.failed, ['Openlibrary', 'Gutendex'])

    def test_when_every_source_fails_the_result_is_empty_not_an_error(self):
        failing = {n: FakeProvider(n, error=ProviderError('down')) for n in ('openstax', 'openlibrary', 'gutendex')}
        with self.assertLogs('library.service', level='WARNING'):
            result = search_books('x', providers=failing)
        self.assertEqual(result.books, [])
        self.assertEqual(len(result.failed), 3)


class SearchCachingTests(ServiceTestCase):
    def test_identical_searches_are_served_from_the_cache(self):
        providers = make_providers(openstax=FakeProvider('openstax', [make_book('openstax', 'a')]))
        first = search_books('Algebra', providers=providers)
        second = search_books('  algebra ', providers=providers)
        self.assertEqual(len(providers['openstax'].calls), 1)
        self.assertEqual(self.ids(first), self.ids(second))

    def test_different_kinds_and_pages_are_cached_separately(self):
        providers = make_providers()
        search_books('x', providers=providers)
        search_books('x', kind='textbooks', providers=providers)
        search_books('x', page=2, providers=providers)
        self.assertEqual(len(providers['openstax'].calls), 3)

    def test_partial_results_are_not_cached(self):
        providers = make_providers(openlibrary=FakeProvider('openlibrary', error=ProviderError('down')))
        with self.assertLogs('library.service', level='WARNING'):
            self.assertTrue(search_books('x', providers=providers).failed)
        providers['openlibrary'].error = None
        cache.delete(down_key('openlibrary'))  # the cooldown would otherwise skip it
        self.assertEqual(search_books('x', providers=providers).failed, [])
        self.assertEqual(len(providers['openlibrary'].calls), 2)

    def ids(self, result):
        return [book.external_id for book in result.books]


class DedupeTests(SimpleTestCase):
    def test_same_title_and_author_collapse_ignoring_case_and_punctuation(self):
        books = [
            make_book('openlibrary', '1', title='Algebra!', authors=('Ann Author',)),
            make_book('gutendex', '2', title='algebra', authors=('ann author',)),
        ]
        self.assertEqual(len(dedupe(books)), 1)

    def test_the_more_open_copy_wins_and_keeps_the_first_position_and_cover(self):
        books = [
            make_book('openlibrary', '1', title='Algebra', authors=('Ann',), cover_url='cover.jpg'),
            make_book('openlibrary', '2', title='Geometry'),
            make_book('gutendex', '3', title='Algebra', authors=('Ann',), access=ACCESS_OPEN),
        ]
        result = dedupe(books)
        self.assertEqual([b.external_id for b in result], ['3', '2'])
        self.assertEqual(result[0].cover_url, 'cover.jpg')

    def test_borrowing_beats_catalogue_only_but_not_open_access(self):
        info = make_book('a', '1', title='T', authors=('X',))
        borrow = make_book('b', '2', title='T', authors=('X',), access=ACCESS_BORROW)
        openbook = make_book('c', '3', title='T', authors=('X',), access=ACCESS_OPEN)
        self.assertEqual(dedupe([info, borrow])[0].external_id, '2')
        self.assertEqual(dedupe([borrow, openbook])[0].external_id, '3')
        self.assertEqual(dedupe([openbook, borrow])[0].external_id, '3')

    def test_a_shared_isbn_marks_a_duplicate(self):
        books = [
            make_book('a', '1', title='Calculus', authors=('A',), isbns=('9781',)),
            make_book('b', '2', title='Calculus: Early Transcendentals', authors=('B',), isbns=('9781', '9782')),
        ]
        self.assertEqual(len(dedupe(books)), 1)

    def test_same_title_by_different_authors_stays_separate(self):
        books = [
            make_book('a', '1', title='Algebra', authors=('Ann',)),
            make_book('b', '2', title='Algebra', authors=('Bob',)),
        ]
        self.assertEqual(len(dedupe(books)), 2)


class GetBookTests(ServiceTestCase):
    def test_returns_the_provider_detail_and_caches_it(self):
        book = make_book('openstax', 'algebra-1')
        providers = make_providers(openstax=FakeProvider('openstax', detail=book))
        self.assertEqual(get_book('openstax', 'algebra-1', providers=providers), book)
        self.assertEqual(get_book('openstax', 'algebra-1', providers=providers), book)
        self.assertEqual(len(providers['openstax'].calls), 1)

    def test_unknown_providers_are_not_found(self):
        with self.assertRaises(BookNotFound):
            get_book('nope', '1', providers=make_providers())

    def test_provider_errors_propagate_and_are_not_cached(self):
        provider = FakeProvider('openstax', detail=ProviderError('down'))
        providers = make_providers(openstax=provider)
        for _ in range(2):
            with self.assertRaises(ProviderError):
                get_book('openstax', 'x', providers=providers)
        self.assertEqual(len(provider.calls), 2)

    def test_not_found_propagates(self):
        providers = make_providers(openstax=FakeProvider('openstax', detail=BookNotFound('x')))
        with self.assertRaises(BookNotFound):
            get_book('openstax', 'x', providers=providers)
