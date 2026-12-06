from django.contrib.auth.models import AnonymousUser, User
from django.test import RequestFactory, TestCase
from django.urls import resolve

from main.context_processors import navigation
from main.templatetags.ui import ICON_PATHS


def request_for(path, user):
    request = RequestFactory().get(path)
    request.user = user
    request.resolver_match = resolve(path)
    return request


class NavigationTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user('alice', password='pass12345!')

    def nav(self, path):
        return navigation(request_for(path, self.alice))

    def active(self, items):
        return [item['label'] for item in items if item['active']]

    def test_anonymous_users_get_no_navigation(self):
        self.assertEqual(navigation(request_for('/', AnonymousUser())), {})

    def test_home_is_active_on_the_feed(self):
        nav = self.nav('/')
        self.assertEqual(self.active(nav['nav_primary']), ['Home'])
        self.assertEqual(self.active(nav['nav_personal']), [])

    def test_messages_is_active_on_the_chat_page(self):
        self.assertEqual(self.active(self.nav('/chat/messages/')['nav_primary']), ['Messages'])

    def test_library_stays_active_in_the_book_viewer(self):
        self.assertEqual(self.active(self.nav('/library/openstax/algebra-1')['nav_primary']), ['Library'])

    def test_saved_is_a_personal_item_and_active_on_the_saved_page(self):
        nav = self.nav('/saved/')
        self.assertEqual(self.active(nav['nav_personal']), ['Saved'])
        self.assertEqual(self.active(nav['nav_primary']), [])

    def test_campus_is_active_on_the_campus_feed(self):
        self.assertEqual(self.active(self.nav('/campus/')['nav_primary']), ['Campus'])

    def test_leaderboard_is_active_on_the_leaderboard_page(self):
        self.assertEqual(self.active(self.nav('/leaderboard/')['nav_primary']), ['Leaderboard'])

    def test_my_profile_is_active_only_on_your_own_profile(self):
        User.objects.create_user('bob', password='pass12345!')
        self.assertEqual(self.active(self.nav('/profile/alice')['nav_personal']), ['My profile'])
        self.assertEqual(self.active(self.nav('/profile/bob')['nav_personal']), [])

    def test_settings_is_active_on_the_settings_page(self):
        self.assertEqual(self.active(self.nav('/settings/')['nav_personal']), ['Settings'])

    def test_my_profile_links_to_the_current_user(self):
        links = {item['label']: item['url'] for item in self.nav('/')['nav_personal']}
        self.assertEqual(links['My profile'], '/profile/alice')

    def test_every_navigation_icon_exists(self):
        nav = self.nav('/')
        icons = {item['icon'] for item in nav['nav_primary'] + nav['nav_personal']}
        self.assertLessEqual(icons, set(ICON_PATHS))
