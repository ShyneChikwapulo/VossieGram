from datetime import datetime, timezone as dt_timezone
from unittest import mock

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase

from points import rules, services
from points.rules import Rule


def at(day, hour=12, month=12):
    return datetime(2026, month, day, hour, 0, tzinfo=dt_timezone.utc)


class WeekStartTests(SimpleTestCase):
    def test_a_midweek_moment_maps_to_the_monday_before(self):
        self.assertEqual(services.week_start(at(2)), at(30, 0, month=11))  # Wednesday

    def test_monday_midnight_starts_its_own_week(self):
        self.assertEqual(services.week_start(at(7, 0)), at(7, 0))

    def test_sunday_night_still_belongs_to_the_week_before(self):
        self.assertEqual(services.week_start(at(6, 23)), at(30, 0, month=11))

    def test_the_default_is_this_week(self):
        with mock.patch('points.services.timezone.now', return_value=at(2)):
            self.assertEqual(services.week_start(), at(30, 0, month=11))


class LeaderboardTests(TestCase):
    def setUp(self):
        self.enterContext(mock.patch.dict(rules.RULES, {
            'test_open': Rule(amount=3),
            'test_big': Rule(amount=10),
        }))
        self.ada = User.objects.create_user('ada', password='x')
        self.kofi = User.objects.create_user('kofi', password='x')
        self.thandi = User.objects.create_user('thandi', password='x')

    def rows(self, **kwargs):
        return [(entry.rank, entry.user.username, entry.xp) for entry in services.leaderboard(**kwargs)]

    def test_it_orders_by_total_xp_highest_first(self):
        services.award(self.ada, 'test_big', when=at(2))
        services.award(self.ada, 'test_open', when=at(2))
        services.award(self.kofi, 'test_big', when=at(2))
        services.award(self.thandi, 'test_open', when=at(2))
        self.assertEqual(self.rows(), [(1, 'ada', 13), (2, 'kofi', 10), (3, 'thandi', 3)])

    def test_users_without_xp_are_not_listed(self):
        self.assertEqual(self.rows(), [])
        services.award(self.ada, 'test_open', when=at(2))
        self.assertEqual(self.rows(), [(1, 'ada', 3)])

    def test_inactive_users_are_left_out(self):
        services.award(self.ada, 'test_open', when=at(2))
        services.award(self.kofi, 'test_big', when=at(2))
        User.objects.filter(pk=self.kofi.pk).update(is_active=False)
        self.assertEqual(self.rows(), [(1, 'ada', 3)])

    def test_a_tie_goes_to_whoever_reached_the_total_first(self):
        services.award(self.ada, 'test_open', when=at(2, 9))
        services.award(self.kofi, 'test_open', when=at(2, 10))
        self.assertEqual(self.rows(), [(1, 'ada', 3), (2, 'kofi', 3)])

    def test_the_tie_break_uses_the_moment_the_total_was_reached(self):
        services.award(self.ada, 'test_open', when=at(2, 7))
        services.award(self.ada, 'test_open', when=at(2, 11))
        services.award(self.kofi, 'test_open', when=at(2, 8))
        services.award(self.kofi, 'test_open', when=at(2, 9))
        self.assertEqual(self.rows(), [(1, 'kofi', 6), (2, 'ada', 6)])

    def test_the_limit_caps_the_list(self):
        services.award(self.ada, 'test_big', when=at(2))
        services.award(self.kofi, 'test_open', when=at(2))
        services.award(self.thandi, 'test_open', when=at(3))
        self.assertEqual(self.rows(limit=2), [(1, 'ada', 10), (2, 'kofi', 3)])

    def test_the_limit_must_be_positive(self):
        with self.assertRaises(ValueError):
            services.leaderboard(limit=0)

    def test_since_only_counts_awards_from_that_moment(self):
        since = at(30, 0, month=11)
        services.award(self.ada, 'test_big', when=at(20, month=11))
        services.award(self.kofi, 'test_open', when=at(1))
        services.award(self.thandi, 'test_open', when=since)  # exactly at the start counts
        self.assertEqual(self.rows(), [(1, 'ada', 10), (2, 'thandi', 3), (3, 'kofi', 3)])
        self.assertEqual(self.rows(since=since), [(1, 'thandi', 3), (2, 'kofi', 3)])

    def test_it_makes_two_queries_however_many_users_there_are(self):
        for number in range(5):
            user = User.objects.create_user(f'extra{number}', password='x')
            services.award(user, 'test_open', when=at(2))
        services.award(self.ada, 'test_big', when=at(2))
        with self.assertNumQueries(2):
            entries = services.leaderboard()
            self.assertEqual(len(entries), 6)
            self.assertEqual([entry.user.username for entry in entries][0], 'ada')
