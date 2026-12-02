from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings

from access.models import InviteCode
from main.throttle import _key

URL = '/login-or-register'
PASSWORD = 'Zebra-lamp-42!'


@override_settings(LOGIN_ATTEMPT_LIMIT=3, LOGIN_IP_LIMIT=5, LOGIN_ATTEMPT_WINDOW=900)
class LoginThrottleTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        User.objects.create_user('alice', password=PASSWORD)
        User.objects.create_user('bob', password=PASSWORD)

    def attempt(self, username='alice', password='wrong', **extra):
        return self.client.post(URL, {'signin': '', 'username': username, 'password': password}, **extra)

    def fail(self, times, username='alice', **extra):
        for _ in range(times):
            self.assertEqual(self.attempt(username, **extra).status_code, 200)

    def test_a_username_is_locked_after_too_many_failures(self):
        self.fail(3)
        response = self.attempt(password=PASSWORD)  # even the right password is refused
        self.assertEqual(response.status_code, 429)
        self.assertContains(response, 'Too many failed attempts', status_code=429)
        self.assertContains(response, 'name="signin"', status_code=429)
        self.assertGreater(int(response['Retry-After']), 0)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_other_usernames_are_not_affected(self):
        self.fail(3)
        self.assertEqual(self.attempt('bob', PASSWORD).status_code, 302)

    def test_a_successful_login_resets_the_username_counter(self):
        self.fail(2)
        self.assertEqual(self.attempt(password=PASSWORD).status_code, 302)
        self.client.post('/logout')
        self.fail(2)
        self.assertEqual(self.attempt(password=PASSWORD).status_code, 302)

    def test_usernames_are_counted_ignoring_case(self):
        for name in ('ALICE', 'Alice', 'alice'):
            self.attempt(name)
        self.assertEqual(self.attempt('alice', PASSWORD).status_code, 429)

    def test_unknown_usernames_are_throttled_in_the_same_way(self):
        self.fail(3, username='ghost')
        self.assertEqual(self.attempt('ghost').status_code, 429)

    def test_an_address_is_locked_after_too_many_failures_across_usernames(self):
        for i in range(5):
            self.attempt(f'user{i}', REMOTE_ADDR='10.0.0.1')
        self.assertEqual(self.attempt('bob', PASSWORD, REMOTE_ADDR='10.0.0.1').status_code, 429)

    def test_other_addresses_are_not_affected_by_a_locked_one(self):
        for i in range(5):
            self.attempt(f'user{i}', REMOTE_ADDR='10.0.0.1')
        self.assertEqual(self.attempt('bob', PASSWORD, REMOTE_ADDR='10.0.0.2').status_code, 302)

    def test_the_lock_expires_after_the_window(self):
        with mock.patch('main.throttle.now', return_value=1000.0):
            self.fail(3)
            self.assertEqual(self.attempt(password=PASSWORD).status_code, 429)
        with mock.patch('main.throttle.now', return_value=1000.0 + 901):
            self.assertEqual(self.attempt(password=PASSWORD).status_code, 302)

    def test_signing_up_is_not_throttled(self):
        self.fail(3)
        invite = InviteCode.objects.create()
        response = self.client.post(URL, {
            'signup': '', 'username': 'newbie', 'email': 'newbie@example.com',
            'password': PASSWORD, 'password2': PASSWORD, 'invite_code': invite.code,
        })
        self.assertRedirects(response, '/settings/', fetch_redirect_response=False)

    def test_cache_keys_never_contain_the_username(self):
        self.assertNotIn('alice', _key('user', 'Alice'))
        self.assertEqual(_key('user', 'Alice'), _key('user', ' alice '))
