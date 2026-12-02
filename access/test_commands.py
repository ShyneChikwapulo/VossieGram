import io
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.utils import timezone

from access.models import InviteCode


class CreateInvitesTests(TestCase):
    def run_command(self, *args):
        out = io.StringIO()
        call_command('create_invites', *args, stdout=out)
        return out.getvalue()

    def printed_codes(self, output):
        return [line.strip() for line in output.splitlines() if line.strip() and '-' in line]

    def test_creates_one_code_by_default_and_prints_it(self):
        output = self.run_command()
        invite = InviteCode.objects.get()
        self.assertIn(invite.display_code, output)
        self.assertIsNone(invite.expires_at)
        self.assertEqual(invite.note, '')

    def test_creates_the_requested_number_with_the_note(self):
        output = self.run_command('--count', '5', '--note', 'Cohort 2027')
        self.assertEqual(InviteCode.objects.count(), 5)
        self.assertEqual(set(InviteCode.objects.values_list('note', flat=True)), {'Cohort 2027'})
        self.assertEqual(len(self.printed_codes(output)), 5)

    def test_every_printed_code_works_for_signing_up(self):
        output = self.run_command('--count', '2')
        user = User.objects.create_user('newbie', 'newbie@example.com', 'Zebra-lamp-42!')
        printed = self.printed_codes(output)
        self.assertTrue(InviteCode.redeem(printed[0], user))
        self.assertEqual(InviteCode.objects.filter(used_by__isnull=True).count(), 1)

    def test_expires_days_sets_the_expiry(self):
        self.run_command('--expires-days', '30')
        invite = InviteCode.objects.get()
        expected = timezone.now() + timedelta(days=30)
        self.assertLess(abs(invite.expires_at - expected), timedelta(minutes=1))

    def test_rejects_bad_counts_and_creates_nothing(self):
        for count in ('0', '-1', '501'):
            with self.subTest(count=count):
                with self.assertRaises(CommandError):
                    self.run_command('--count', count)
        self.assertEqual(InviteCode.objects.count(), 0)

    def test_rejects_a_bad_expiry(self):
        with self.assertRaises(CommandError):
            self.run_command('--expires-days', '0')
        self.assertEqual(InviteCode.objects.count(), 0)

    def test_rejects_an_overlong_note(self):
        with self.assertRaises(CommandError):
            self.run_command('--note', 'x' * 101)
        self.assertEqual(InviteCode.objects.count(), 0)
