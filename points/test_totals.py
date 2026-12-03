from django.contrib.auth.models import User
from django.test import TestCase

from points import rules, services
from points.rules import Rule
from unittest import mock


class TotalsTests(TestCase):
    def setUp(self):
        self.enterContext(mock.patch.dict(rules.RULES, {'test_open': Rule(amount=3)}))
        self.ada = User.objects.create_user('ada', password='x')
        self.kofi = User.objects.create_user('kofi', password='x')
        self.thandi = User.objects.create_user('thandi', password='x')

    def test_no_ids_gives_an_empty_result(self):
        self.assertEqual(services.totals([]), {})

    def test_it_sums_each_requested_user(self):
        services.award(self.ada, 'test_open')
        services.award(self.ada, 'test_open')
        services.award(self.kofi, 'test_open')
        self.assertEqual(
            services.totals([self.ada.pk, self.kofi.pk]),
            {self.ada.pk: 6, self.kofi.pk: 3},
        )

    def test_users_without_xp_and_users_not_asked_for_are_left_out(self):
        services.award(self.ada, 'test_open')
        services.award(self.kofi, 'test_open')
        self.assertEqual(services.totals([self.ada.pk, self.thandi.pk]), {self.ada.pk: 3})
