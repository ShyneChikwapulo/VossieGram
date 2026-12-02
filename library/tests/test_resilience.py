import time

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from library.providers.base import ProviderError
from library.service import down_key, search_books
from library.tests.test_service import FakeProvider, make_book, make_providers


class SlowProvider(FakeProvider):
    def __init__(self, name, delay):
        super().__init__(name, [make_book(name, 'slow')])
        self.delay = delay

    def search(self, query, **kwargs):
        time.sleep(self.delay)
        return super().search(query, **kwargs)


class ResilienceTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    @override_settings(BOOKS_SEARCH_DEADLINE=0.05)
    def test_a_source_that_misses_the_deadline_is_reported_and_the_rest_answer(self):
        providers = make_providers(
            openstax=FakeProvider('openstax', [make_book('openstax', 'a1')]),
            gutendex=SlowProvider('gutendex', delay=0.5),
        )
        started = time.monotonic()
        with self.assertLogs('library.service', level='WARNING'):
            result = search_books('x', providers=providers)
        self.assertLess(time.monotonic() - started, 0.4)
        self.assertEqual([book.external_id for book in result.books], ['a1'])
        self.assertEqual(result.failed, ['Gutendex'])

    @override_settings(BOOKS_SEARCH_DEADLINE=0.05)
    def test_a_slow_source_is_skipped_while_it_cools_down(self):
        slow = SlowProvider('gutendex', delay=0.3)
        providers = make_providers(gutendex=slow)
        with self.assertLogs('library.service', level='WARNING'):
            search_books('first', providers=providers)
        self.assertTrue(cache.get(down_key('gutendex')))

        started = time.monotonic()
        result = search_books('second', providers=providers)
        self.assertLess(time.monotonic() - started, 0.2)
        self.assertEqual(result.failed, ['Gutendex'])

        time.sleep(0.4)  # let the first request's worker thread finish
        self.assertEqual(len(slow.calls), 1)

    def test_a_failed_source_is_skipped_for_the_cooldown_then_tried_again(self):
        flaky = FakeProvider('openlibrary', error=ProviderError('down'))
        providers = make_providers(openlibrary=flaky)
        with self.assertLogs('library.service', level='WARNING'):
            search_books('first', providers=providers)

        result = search_books('second', providers=providers)
        self.assertEqual(result.failed, ['Openlibrary'])
        self.assertEqual(len(flaky.calls), 1)

        flaky.error = None
        cache.delete(down_key('openlibrary'))  # what the end of the cooldown does
        self.assertEqual(search_books('third', providers=providers).failed, [])
        self.assertEqual(len(flaky.calls), 2)

    def test_healthy_sources_are_never_marked_down(self):
        search_books('x', providers=make_providers())
        for name in ('openstax', 'openlibrary', 'gutendex'):
            self.assertIsNone(cache.get(down_key(name)))

    def test_when_every_source_is_cooling_down_nothing_is_queried(self):
        providers = make_providers()
        for name in providers:
            cache.set(down_key(name), True, 60)
        result = search_books('x', providers=providers)
        self.assertEqual(result.books, [])
        self.assertEqual(len(result.failed), 3)
        self.assertTrue(all(not provider.calls for provider in providers.values()))


class GracePeriodTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    @override_settings(BOOKS_SEARCH_DEADLINE=3.0, BOOKS_SEARCH_GRACE=0.05)
    def test_stragglers_are_dropped_soon_after_the_first_source_answers(self):
        providers = {
            'openstax': FakeProvider('openstax', [make_book('openstax', 'a1')]),
            'gutendex': SlowProvider('gutendex', delay=1.0),
        }
        started = time.monotonic()
        with self.assertLogs('library.service', level='WARNING'):
            result = search_books('x', providers=providers)
        self.assertLess(time.monotonic() - started, 0.6)
        self.assertEqual([book.external_id for book in result.books], ['a1'])
        self.assertEqual(result.failed, ['Gutendex'])
        self.assertTrue(cache.get(down_key('gutendex')))
        time.sleep(1.0)  # let the straggler's thread finish before the test ends

    @override_settings(BOOKS_SEARCH_DEADLINE=3.0, BOOKS_SEARCH_GRACE=1.0)
    def test_sources_that_answer_within_the_grace_period_are_included(self):
        providers = {
            'openstax': FakeProvider('openstax', [make_book('openstax', 'a1')]),
            'gutendex': SlowProvider('gutendex', delay=0.1),
        }
        result = search_books('x', providers=providers)
        self.assertEqual(sorted(book.external_id for book in result.books), ['a1', 'slow'])
        self.assertEqual(result.failed, [])

    @override_settings(BOOKS_SEARCH_DEADLINE=3.0, BOOKS_SEARCH_GRACE=0.05)
    def test_a_quick_failure_does_not_start_the_grace_period(self):
        providers = {
            'openstax': FakeProvider('openstax', error=ProviderError('down')),
            'gutendex': SlowProvider('gutendex', delay=0.3),
        }
        with self.assertLogs('library.service', level='WARNING'):
            result = search_books('x', providers=providers)
        self.assertEqual([book.external_id for book in result.books], ['slow'])
        self.assertEqual(result.failed, ['Openstax'])
