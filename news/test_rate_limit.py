from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings

from main.tests import make_user
from news import rate_limit


@override_settings(VOTE_RATE_LIMIT=2, VOTE_RATE_WINDOW=60, SAVE_RATE_LIMIT=2, SAVE_RATE_WINDOW=60)
class RateLimitTests(TestCase):
    def setUp(self):
        cache.clear()
        self.alice = make_user('alice')
        self.bob = make_user('bob')

    def use(self, action, user, times):
        for _ in range(times):
            rate_limit.record(action, user)

    def test_under_the_limit_there_is_no_wait(self):
        self.use('vote', self.alice, 1)
        self.assertEqual(rate_limit.retry_after('vote', self.alice), 0)

    def test_at_the_limit_the_wait_is_within_the_window(self):
        self.use('vote', self.alice, 2)
        self.assertTrue(1 <= rate_limit.retry_after('vote', self.alice) <= 60)

    def test_people_and_actions_are_counted_separately(self):
        self.use('vote', self.alice, 2)
        self.assertEqual(rate_limit.retry_after('vote', self.bob), 0)
        self.assertEqual(rate_limit.retry_after('save', self.alice), 0)

    def test_the_window_ends_even_if_the_person_kept_acting(self):
        with mock.patch('news.rate_limit.now', return_value=1000):
            self.use('vote', self.alice, 1)
        with mock.patch('news.rate_limit.now', return_value=1050):
            self.use('vote', self.alice, 1)
            self.assertEqual(rate_limit.retry_after('vote', self.alice), 10)
        with mock.patch('news.rate_limit.now', return_value=1060):
            self.assertEqual(rate_limit.retry_after('vote', self.alice), 0)
