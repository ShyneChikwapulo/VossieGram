from unittest import mock

from django.test import TestCase

from main.tests import make_user
from points import rules, services
from points.rules import Rule


class XPDisplayTests(TestCase):
    def setUp(self):
        self.enterContext(mock.patch.dict(rules.RULES, {'test_big': Rule(amount=10)}))
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.client.force_login(self.alice)

    def earn(self, user, times):
        for _ in range(times):
            services.award(user, 'test_big')

    def test_a_profile_shows_the_level_and_xp_of_the_person_viewed(self):
        self.earn(self.bob, 10)  # 100 XP, level 2
        response = self.client.get('/profile/bob')
        progress = response.context['xp_progress']
        self.assertEqual((progress.level, progress.xp), (2, 100))
        self.assertContains(response, 'Level 2')
        self.assertContains(response, '100 XP')

    def test_a_profile_without_xp_starts_at_level_one(self):
        progress = self.client.get('/profile/bob').context['xp_progress']
        self.assertEqual((progress.level, progress.xp), (1, 0))

    def test_viewing_someone_else_does_not_use_your_own_xp(self):
        self.earn(self.alice, 10)
        progress = self.client.get('/profile/bob').context['xp_progress']
        self.assertEqual(progress.xp, 0)

    def test_the_profile_has_a_progress_bar_for_assistive_technology(self):
        self.earn(self.bob, 5)
        self.assertContains(self.client.get('/profile/bob'), 'role="progressbar"')

    def test_the_sidebar_shows_your_own_level_and_xp(self):
        self.earn(self.alice, 10)
        self.earn(self.bob, 40)
        response = self.client.get('/settings/')
        nav_xp = response.context['nav_xp']
        self.assertEqual((nav_xp.level, nav_xp.xp), (2, 100))
        self.assertContains(response, 'Level 2')
        self.assertNotContains(response, '400 XP')
