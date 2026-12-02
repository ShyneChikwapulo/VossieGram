from datetime import timedelta

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from access.models import ALPHABET, CODE_LENGTH, InviteCode, generate_code


class GenerateCodeTests(SimpleTestCase):
    def test_codes_have_the_expected_length_and_alphabet(self):
        code = generate_code()
        self.assertEqual(len(code), CODE_LENGTH)
        self.assertTrue(set(code) <= set(ALPHABET))

    def test_the_alphabet_has_no_look_alike_characters(self):
        for character in 'IO01':
            self.assertNotIn(character, ALPHABET)

    def test_codes_are_not_repeated(self):
        self.assertEqual(len({generate_code() for _ in range(500)}), 500)


class InviteCodeTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('newbie', 'newbie@example.com', 'Zebra-lamp-42!')

    def test_a_new_invite_gets_a_code_and_is_available(self):
        invite = InviteCode.objects.create(note='Cohort 2027')
        self.assertEqual(len(invite.code), CODE_LENGTH)
        self.assertTrue(invite.is_available)

    def test_the_display_code_is_grouped_in_fours(self):
        invite = InviteCode.objects.create(code='ABCD2345')
        self.assertEqual(invite.display_code, 'ABCD-2345')

    def test_normalise_ignores_case_spaces_and_dashes(self):
        for typed in ('abcd2345', ' ABCD-2345 ', 'abcd 2345', 'aBcD-23 45'):
            with self.subTest(typed=typed):
                self.assertEqual(InviteCode.normalise(typed), 'ABCD2345')
        self.assertEqual(InviteCode.normalise(''), '')

    def test_expired_codes_are_not_available(self):
        invite = InviteCode.objects.create(expires_at=timezone.now() - timedelta(minutes=1))
        self.assertFalse(invite.is_available)
        future = InviteCode.objects.create(expires_at=timezone.now() + timedelta(days=1))
        self.assertTrue(future.is_available)

    def test_available_lists_only_unused_and_unexpired_codes(self):
        open_code = InviteCode.objects.create()
        InviteCode.objects.create(used_by=self.user, used_at=timezone.now())
        InviteCode.objects.create(expires_at=timezone.now() - timedelta(minutes=1))
        self.assertEqual(list(InviteCode.objects.available()), [open_code])

    def test_redeem_marks_the_code_as_used_by_the_user(self):
        invite = InviteCode.objects.create()
        self.assertTrue(InviteCode.redeem(invite.code, self.user))
        invite.refresh_from_db()
        self.assertEqual(invite.used_by, self.user)
        self.assertIsNotNone(invite.used_at)
        self.assertFalse(invite.is_available)

    def test_redeem_accepts_the_code_as_a_person_would_type_it(self):
        invite = InviteCode.objects.create(code='ABCD2345')
        self.assertTrue(InviteCode.redeem(' abcd-2345 ', self.user))
        invite.refresh_from_db()
        self.assertEqual(invite.used_by, self.user)

    def test_a_code_can_only_be_redeemed_once(self):
        invite = InviteCode.objects.create()
        other = User.objects.create_user('other', 'other@example.com', 'Zebra-lamp-42!')
        self.assertTrue(InviteCode.redeem(invite.code, self.user))
        self.assertFalse(InviteCode.redeem(invite.code, other))
        invite.refresh_from_db()
        self.assertEqual(invite.used_by, self.user)

    def test_redeem_rejects_unknown_expired_and_blank_codes(self):
        expired = InviteCode.objects.create(expires_at=timezone.now() - timedelta(minutes=1))
        for code in ('ZZZZZZZZ', expired.code, '', '   '):
            with self.subTest(code=code):
                self.assertFalse(InviteCode.redeem(code, self.user))
        expired.refresh_from_db()
        self.assertIsNone(expired.used_by)
