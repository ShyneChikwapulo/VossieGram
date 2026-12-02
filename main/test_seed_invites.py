import io
import tempfile

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, override_settings

from access.models import InviteCode
from main.management.commands.seed_demo import DEMO_INVITE_COUNT, DEMO_INVITE_NOTE


class SeedDemoInviteTests(TestCase):
    def setUp(self):
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        self.enterContext(override_settings(MEDIA_ROOT=media.name, DEBUG=True))

    def run_command(self, *args):
        out = io.StringIO()
        call_command('seed_demo', *args, stdout=out)
        return out.getvalue()

    def demo_invites(self):
        return InviteCode.objects.filter(note=DEMO_INVITE_NOTE)

    def test_creates_open_invite_codes_and_prints_them(self):
        output = self.run_command()
        invites = list(self.demo_invites())
        self.assertEqual(len(invites), DEMO_INVITE_COUNT)
        for invite in invites:
            self.assertTrue(invite.is_available)
            self.assertIn(invite.display_code, output)

    def test_running_twice_does_not_add_more_codes(self):
        self.run_command()
        self.run_command()
        self.assertEqual(self.demo_invites().count(), DEMO_INVITE_COUNT)

    def test_reset_replaces_the_demo_codes_but_keeps_other_codes(self):
        mine = InviteCode.objects.create(note='Cohort 2027')
        self.run_command()
        first = set(self.demo_invites().values_list('code', flat=True))
        self.run_command('--reset')
        second = set(self.demo_invites().values_list('code', flat=True))
        self.assertEqual(len(second), DEMO_INVITE_COUNT)
        self.assertTrue(first.isdisjoint(second))
        self.assertTrue(InviteCode.objects.filter(pk=mine.pk).exists())

    def test_a_printed_code_lets_someone_sign_up(self):
        self.run_command()
        invite = self.demo_invites().first()
        response = self.client.post('/login-or-register', {
            'signup': '', 'username': 'newbie', 'email': 'newbie@example.com',
            'password': 'Zebra-lamp-42!', 'password2': 'Zebra-lamp-42!',
            'invite_code': invite.display_code,
        })
        self.assertRedirects(response, '/settings/', fetch_redirect_response=False)
        self.assertTrue(User.objects.filter(username='newbie').exists())
