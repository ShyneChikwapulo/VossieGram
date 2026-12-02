from datetime import timedelta

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone

from access.models import InviteCode
from main.forms import SignUpForm
from main.models import Profile

URL = '/login-or-register'
PASSWORD = 'Zebra-lamp-42!'


class SignInTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.user = User.objects.create_user('alice', 'alice@example.com', PASSWORD)

    def sign_in(self, **overrides):
        data = {'signin': '', 'username': 'alice', 'password': PASSWORD, **overrides}
        return self.client.post(URL, data)

    def test_the_sign_in_form_is_shown_by_default(self):
        response = self.client.get(URL)
        self.assertTemplateUsed(response, 'auth.html')
        self.assertContains(response, 'name="signin"')
        self.assertNotContains(response, 'name="signup"')

    def test_the_sign_up_form_is_shown_for_mode_signup(self):
        response = self.client.get(URL, {'mode': 'signup'})
        self.assertContains(response, 'name="signup"')
        self.assertContains(response, 'name="password2"')
        self.assertNotContains(response, 'name="signin"')

    def test_signed_in_users_are_redirected_away(self):
        self.client.force_login(self.user)
        self.assertRedirects(self.client.get(URL), '/', fetch_redirect_response=False)
        self.assertRedirects(self.client.get(URL, {'next': '/library/'}), '/library/', fetch_redirect_response=False)

    def test_a_valid_login_goes_home_and_signs_in(self):
        response = self.sign_in()
        self.assertRedirects(response, '/', fetch_redirect_response=False)
        self.assertEqual(int(self.client.session['_auth_user_id']), self.user.pk)

    def test_login_returns_to_a_safe_next_url(self):
        response = self.sign_in(next='/library/')
        self.assertRedirects(response, '/library/', fetch_redirect_response=False)

    def test_login_ignores_external_next_urls(self):
        for target in ('https://evil.example/', '//evil.example/', 'javascript:alert(1)'):
            with self.subTest(target=target):
                self.client.logout()
                self.assertRedirects(self.sign_in(next=target), '/', fetch_redirect_response=False)

    def test_unsafe_next_urls_are_never_put_in_the_page(self):
        self.assertNotContains(self.client.get(URL, {'next': 'https://evil.example/'}), 'evil.example')
        self.assertContains(self.client.get(URL, {'next': '/library/'}), 'name="next" value="/library/"')

    def test_wrong_credentials_show_a_generic_error_and_do_not_sign_in(self):
        for overrides in ({'password': 'wrong'}, {'username': 'nobody'}):
            with self.subTest(overrides=overrides):
                response = self.sign_in(**overrides)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'correct username and password')
                self.assertContains(response, 'role="alert"')
                self.assertNotIn('_auth_user_id', self.client.session)

    def test_inactive_users_cannot_log_in(self):
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        self.assertEqual(self.sign_in().status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_missing_fields_do_not_crash(self):
        self.assertEqual(self.client.post(URL, {'signin': ''}).status_code, 200)


class SignUpTests(TestCase):
    def setUp(self):
        User.objects.create_user('Alice', 'alice@example.com', PASSWORD)
        self.invite = InviteCode.objects.create()

    def sign_up(self, **overrides):
        data = {
            'signup': '', 'username': 'newbie', 'email': 'newbie@example.com',
            'password': PASSWORD, 'password2': PASSWORD,
            'invite_code': self.invite.code, **overrides,
        }
        return self.client.post(URL, data)

    def test_a_valid_signup_creates_the_user_and_profile_and_signs_in(self):
        response = self.sign_up()
        self.assertRedirects(response, '/settings/', fetch_redirect_response=False)
        user = User.objects.get(username='newbie')
        self.assertEqual(user.email, 'newbie@example.com')
        self.assertTrue(Profile.objects.filter(user=user).exists())
        self.assertEqual(int(self.client.session['_auth_user_id']), user.pk)

    def test_usernames_are_unique_ignoring_case(self):
        response = self.sign_up(username='alice')
        self.assertContains(response, 'already taken')
        self.assertEqual(User.objects.count(), 1)

    def test_emails_are_unique_ignoring_case(self):
        response = self.sign_up(email='ALICE@example.com')
        self.assertContains(response, 'already exists')
        self.assertEqual(User.objects.count(), 1)

    def test_passwords_must_match(self):
        response = self.sign_up(password2='Something-else-1!')
        self.assertContains(response, 'do not match')
        self.assertFalse(User.objects.filter(username='newbie').exists())

    def test_weak_passwords_are_rejected(self):
        response = self.sign_up(password='12345678', password2='12345678')
        self.assertContains(response, 'too common')
        self.assertFalse(User.objects.filter(username='newbie').exists())

    def test_usernames_may_only_contain_safe_characters(self):
        response = self.sign_up(username='bad name')
        self.assertContains(response, 'Enter a valid username')
        self.assertFalse(User.objects.filter(username='bad name').exists())

    def test_a_failed_signup_keeps_the_entered_text_but_never_the_passwords(self):
        response = self.sign_up(password2='Mismatch-pw-77!')
        self.assertContains(response, 'value="newbie"')
        self.assertContains(response, 'value="newbie@example.com"')
        self.assertNotContains(response, PASSWORD)
        self.assertNotContains(response, 'Mismatch-pw-77!')

    def test_missing_fields_do_not_crash(self):
        response = self.client.post(URL, {'signup': ''})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'role="alert"')


class LogoutTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('alice', password=PASSWORD)
        self.client.force_login(self.user)

    def test_get_is_not_allowed_and_keeps_the_session(self):
        self.assertEqual(self.client.get('/logout').status_code, 405)
        self.assertIn('_auth_user_id', self.client.session)

    def test_post_signs_out_and_returns_to_the_login_page(self):
        response = self.client.post('/logout')
        self.assertRedirects(response, '/login-or-register', fetch_redirect_response=False)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_visitors_who_are_not_signed_in_are_sent_to_the_login_page(self):
        self.client.logout()
        self.assertEqual(self.client.post('/logout').status_code, 302)


class InviteRequiredTests(TestCase):
    def setUp(self):
        self.invite = InviteCode.objects.create(note='Cohort 2027')

    def data(self, **overrides):
        return {
            'signup': '', 'username': 'newbie', 'email': 'newbie@example.com',
            'password': PASSWORD, 'password2': PASSWORD,
            'invite_code': self.invite.code, **overrides,
        }

    def sign_up(self, **overrides):
        return self.client.post(URL, self.data(**overrides))

    def test_the_sign_up_page_asks_for_an_invite_code(self):
        response = self.client.get(URL, {'mode': 'signup'})
        self.assertContains(response, 'name="invite_code"')

    def test_a_valid_code_creates_the_account_and_is_used_up(self):
        response = self.sign_up()
        self.assertRedirects(response, '/settings/', fetch_redirect_response=False)
        user = User.objects.get(username='newbie')
        self.invite.refresh_from_db()
        self.assertEqual(self.invite.used_by, user)

    def test_the_code_may_be_typed_loosely(self):
        typed = f' {self.invite.display_code.lower()} '
        response = self.sign_up(invite_code=typed)
        self.assertRedirects(response, '/settings/', fetch_redirect_response=False)

    def test_a_missing_code_is_rejected(self):
        for value in ('', '   '):
            with self.subTest(value=value):
                response = self.sign_up(invite_code=value)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'role="alert"')
                self.assertFalse(User.objects.filter(username='newbie').exists())

    def test_unknown_used_and_expired_codes_get_the_same_message(self):
        earlier = User.objects.create_user('earlier', 'earlier@example.com', PASSWORD)
        used = InviteCode.objects.create()
        InviteCode.redeem(used.code, earlier)
        expired = InviteCode.objects.create(expires_at=timezone.now() - timedelta(minutes=1))
        for code in ('ZZZZZZZZ', used.code, expired.code):
            with self.subTest(code=code):
                response = self.sign_up(invite_code=code)
                self.assertContains(response, 'not valid')
                self.assertFalse(User.objects.filter(username='newbie').exists())

    def test_a_failed_signup_does_not_use_up_the_code(self):
        self.sign_up(password2='Mismatch-pw-77!')
        self.invite.refresh_from_db()
        self.assertIsNone(self.invite.used_by)
        self.assertRedirects(self.sign_up(), '/settings/', fetch_redirect_response=False)

    def test_a_code_cannot_create_two_accounts(self):
        self.sign_up()
        self.client.logout()
        response = self.sign_up(username='second', email='second@example.com')
        self.assertContains(response, 'not valid')
        self.assertFalse(User.objects.filter(username='second').exists())

    def test_a_code_used_between_validation_and_saving_creates_no_account(self):
        form = SignUpForm(self.data())
        self.assertTrue(form.is_valid())
        rival = User.objects.create_user('rival', 'rival@example.com', PASSWORD)
        InviteCode.redeem(self.invite.code, rival)
        self.assertIsNone(form.save())
        self.assertFalse(User.objects.filter(username='newbie').exists())
        self.assertIn('invite_code', form.errors)

    def test_the_code_is_kept_in_the_form_after_an_error(self):
        response = self.sign_up(password2='Mismatch-pw-77!')
        self.assertContains(response, f'value="{self.invite.code}"')
