from datetime import timedelta
from unittest import mock

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from main.tests import make_user
from points import rules, services, views
from points.rules import Rule

URL = '/leaderboard/'


class LeaderboardPageTests(TestCase):
    def setUp(self):
        self.enterContext(mock.patch.dict(rules.RULES, {
            'test_big': Rule(amount=10),
            'test_open': Rule(amount=3),
        }))
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.carol = make_user('carol')
        self.client.force_login(self.alice)
        self.long_ago = timezone.now() - timedelta(days=30)

    def get(self, **params):
        return self.client.get(URL, params)

    def rows(self, response):
        return [
            (row['rank'], row['user'].username, row['xp'], row['level'], row['is_you'])
            for row in response.context['rows']
        ]

    def active_tabs(self, response):
        return [tab['label'] for tab in response.context['tabs'] if tab['active']]

    def test_the_name_resolves_to_the_url(self):
        self.assertEqual(reverse('leaderboard'), URL)

    def test_it_needs_a_signed_in_user(self):
        self.client.logout()
        response = self.get()
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login-or-register', response['Location'])

    def test_only_get_is_allowed(self):
        self.assertEqual(self.client.post(URL).status_code, 405)

    def test_this_week_is_the_default_and_counts_only_recent_xp(self):
        services.award(self.bob, 'test_big')
        services.award(self.carol, 'test_open')
        services.award(self.carol, 'test_big', when=self.long_ago)
        response = self.get()
        self.assertEqual(self.rows(response), [(1, 'bob', 10, 1, False), (2, 'carol', 3, 1, False)])
        self.assertEqual(self.active_tabs(response), ['This week'])

    def test_all_time_counts_everything(self):
        services.award(self.bob, 'test_big')
        services.award(self.carol, 'test_open')
        services.award(self.carol, 'test_big', when=self.long_ago)
        response = self.get(period='all')
        self.assertEqual(self.rows(response), [(1, 'carol', 13, 1, False), (2, 'bob', 10, 1, False)])
        self.assertEqual(self.active_tabs(response), ['All time'])

    def test_an_unknown_period_falls_back_to_this_week(self):
        services.award(self.bob, 'test_big')
        response = self.get(period='forever')
        self.assertEqual(self.rows(response), [(1, 'bob', 10, 1, False)])
        self.assertEqual(self.active_tabs(response), ['This week'])

    def test_the_level_always_comes_from_all_time_xp(self):
        for _ in range(40):
            services.award(self.bob, 'test_big', when=self.long_ago)  # 400 XP, level 3
        services.award(self.bob, 'test_big')
        self.assertEqual(self.rows(self.get()), [(1, 'bob', 10, 3, False)])

    def test_your_own_row_is_marked(self):
        services.award(self.alice, 'test_open')
        services.award(self.bob, 'test_open')
        flags = {row[1]: row[4] for row in self.rows(self.get())}
        self.assertEqual(flags, {'alice': True, 'bob': False})

    def test_your_progress_is_shown_even_without_xp(self):
        progress = self.get().context['progress']
        self.assertEqual((progress.level, progress.xp), (1, 0))

    def test_your_progress_uses_your_all_time_xp(self):
        services.award(self.alice, 'test_big', when=self.long_ago)
        services.award(self.alice, 'test_open')
        self.assertEqual(self.get().context['progress'].xp, 13)

    def test_an_empty_board_says_so(self):
        self.assertContains(self.get(), 'Nobody has earned XP yet')

    def test_each_row_links_to_the_profile(self):
        services.award(self.bob, 'test_open')
        self.assertContains(self.get(), 'href="/profile/bob"')

    def test_the_board_is_limited_to_the_top_entries(self):
        for number in range(views.BOARD_SIZE + 3):
            services.award(make_user(f'fan{number}'), 'test_open')
        self.assertEqual(len(self.get().context['rows']), views.BOARD_SIZE)

    def test_the_sidebar_marks_the_leaderboard_as_current(self):
        self.assertRegex(self.get().content.decode(), r'href="/leaderboard/"\s+aria-current="page"')
