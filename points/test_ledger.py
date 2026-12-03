from datetime import datetime, timedelta, timezone as dt_timezone
from unittest import mock

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase

from points import rules, services
from points.models import XPAward
from points.rules import Rule

NOON = datetime(2026, 12, 2, 12, 0, tzinfo=dt_timezone.utc)


class RuleTests(SimpleTestCase):
    def test_amounts_must_be_positive(self):
        for amount in (0, -5):
            with self.subTest(amount=amount):
                with self.assertRaises(ValueError):
                    Rule(amount=amount)

    def test_daily_caps_must_be_positive_when_set(self):
        with self.assertRaises(ValueError):
            Rule(amount=5, daily_cap=0)
        self.assertIsNone(Rule(amount=5).daily_cap)


class LedgerTestCase(TestCase):
    def setUp(self):
        self.enterContext(mock.patch.dict(rules.RULES, {
            'test_open': Rule(amount=3),
            'test_capped': Rule(amount=5, daily_cap=2),
        }))
        self.user = User.objects.create_user('ada', password='x')
        self.other = User.objects.create_user('kofi', password='x')


class AwardTests(LedgerTestCase):
    def test_an_award_adds_a_ledger_row_with_the_rules_amount(self):
        award = services.award(self.user, 'test_open', when=NOON)
        self.assertEqual((award.user, award.reason, award.amount), (self.user, 'test_open', 3))
        self.assertEqual(award.created_at, NOON)
        self.assertEqual(XPAward.objects.count(), 1)

    def test_callers_cannot_choose_the_amount(self):
        with self.assertRaises(TypeError):
            services.award(self.user, 'test_open', amount=1000)
        self.assertEqual(XPAward.objects.count(), 0)

    def test_unknown_reasons_are_refused(self):
        with self.assertRaises(ValueError):
            services.award(self.user, 'made_up')
        self.assertEqual(XPAward.objects.count(), 0)

    def test_the_same_key_awards_only_once(self):
        first = services.award(self.user, 'test_open', key='post:1')
        second = services.award(self.user, 'test_open', key='post:1')
        self.assertIsNotNone(first)
        self.assertIsNone(second)
        self.assertEqual(XPAward.objects.count(), 1)

    def test_different_keys_and_different_users_award_separately(self):
        self.assertIsNotNone(services.award(self.user, 'test_open', key='post:1'))
        self.assertIsNotNone(services.award(self.user, 'test_open', key='post:2'))
        self.assertIsNotNone(services.award(self.other, 'test_open', key='post:1'))
        self.assertEqual(XPAward.objects.count(), 3)

    def test_without_a_key_every_call_awards(self):
        for _ in range(3):
            self.assertIsNotNone(services.award(self.user, 'test_open'))
        self.assertEqual(XPAward.objects.count(), 3)

    def test_a_daily_cap_stops_further_awards_that_day(self):
        self.assertIsNotNone(services.award(self.user, 'test_capped', when=NOON))
        self.assertIsNotNone(services.award(self.user, 'test_capped', when=NOON + timedelta(hours=1)))
        self.assertIsNone(services.award(self.user, 'test_capped', when=NOON + timedelta(hours=2)))
        self.assertEqual(XPAward.objects.count(), 2)

    def test_the_cap_resets_on_the_next_utc_day(self):
        late = datetime(2026, 12, 2, 23, 59, tzinfo=dt_timezone.utc)
        services.award(self.user, 'test_capped', when=late)
        services.award(self.user, 'test_capped', when=late)
        self.assertIsNone(services.award(self.user, 'test_capped', when=late))
        after_midnight = late + timedelta(minutes=2)
        self.assertIsNotNone(services.award(self.user, 'test_capped', when=after_midnight))

    def test_caps_are_per_user_and_per_reason(self):
        for _ in range(2):
            services.award(self.user, 'test_capped', when=NOON)
        self.assertIsNone(services.award(self.user, 'test_capped', when=NOON))
        self.assertIsNotNone(services.award(self.other, 'test_capped', when=NOON))
        self.assertIsNotNone(services.award(self.user, 'test_open', when=NOON))


class TotalXPTests(LedgerTestCase):
    def test_a_user_with_no_awards_has_zero_xp(self):
        self.assertEqual(services.total_xp(self.user), 0)

    def test_total_xp_sums_only_that_users_awards(self):
        services.award(self.user, 'test_open')
        services.award(self.user, 'test_capped')
        services.award(self.other, 'test_capped')
        self.assertEqual(services.total_xp(self.user), 8)
        self.assertEqual(services.total_xp(self.other), 5)


class LedgerTests(LedgerTestCase):
    def test_existing_awards_cannot_be_changed(self):
        award = services.award(self.user, 'test_open', when=NOON)
        award.amount = 999
        with self.assertRaises(ValueError):
            award.save()
        award.refresh_from_db()
        self.assertEqual(award.amount, 3)

    def test_deleting_a_user_deletes_their_awards(self):
        services.award(self.user, 'test_open')
        services.award(self.other, 'test_open')
        self.user.delete()
        self.assertEqual(list(XPAward.objects.values_list('user__username', flat=True)), ['kofi'])
