from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings

from access.models import InviteCode

URL = '/login-or-register'
PASSWORD = 'Zebra-lamp-42!'


@override_settings(INVITE_ATTEMPT_LIMIT=3, INVITE_ATTEMPT_WINDOW=900)
class InviteThrottleTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.invite = InviteCode.objects.create()

    def sign_up(self, code=None, extra=None, **overrides):
        data = {
            'signup': '', 'username': 'newbie', 'email': 'newbie@example.com',
            'password': PASSWORD, 'password2': PASSWORD,
            'invite_code': self.invite.code if code is None else code,
            **overrides,
        }
        return self.client.post(URL, data, **(extra or {}))

    def fail(self, times, **extra):
        for _ in range(times):
            self.assertEqual(self.sign_up('ZZZZZZZZ', extra=extra).status_code, 200)

    def test_an_address_is_locked_after_too_many_wrong_codes(self):
        self.fail(3)
        response = self.sign_up()  # even the right code is refused while locked
        self.assertEqual(response.status_code, 429)
        self.assertContains(response, 'Too many invalid invite codes', status_code=429)
        self.assertContains(response, 'name="signup"', status_code=429)
        self.assertGreater(int(response['Retry-After']), 0)
        self.assertFalse(User.objects.filter(username='newbie').exists())
        self.invite.refresh_from_db()
        self.assertIsNone(self.invite.used_by)

    def test_signing_up_still_works_below_the_limit(self):
        self.fail(2)
        self.assertRedirects(self.sign_up(), '/settings/', fetch_redirect_response=False)

    def test_other_addresses_are_not_affected_by_a_locked_one(self):
        self.fail(3, REMOTE_ADDR='10.0.0.1')
        response = self.sign_up(extra={'REMOTE_ADDR': '10.0.0.2'})
        self.assertRedirects(response, '/settings/', fetch_redirect_response=False)

    def test_the_lock_expires_after_the_window(self):
        with mock.patch('access.throttle.now', return_value=1000.0):
            self.fail(3)
            self.assertEqual(self.sign_up().status_code, 429)
        with mock.patch('access.throttle.now', return_value=1000.0 + 901):
            self.assertRedirects(self.sign_up(), '/settings/', fetch_redirect_response=False)

    def test_other_sign_up_mistakes_do_not_count(self):
        for _ in range(5):
            response = self.sign_up(password2='Mismatch-pw-77!')
            self.assertEqual(response.status_code, 200)
        self.assertRedirects(self.sign_up(), '/settings/', fetch_redirect_response=False)

    def test_signing_in_is_not_affected_by_a_locked_address(self):
        User.objects.create_user('alice', 'alice@example.com', PASSWORD)
        self.fail(3)
        response = self.client.post(URL, {'signin': '', 'username': 'alice', 'password': PASSWORD})
        self.assertRedirects(response, '/', fetch_redirect_response=False)
