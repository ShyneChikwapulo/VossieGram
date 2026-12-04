import io
import tempfile

from django.contrib.auth.models import User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from chat.models import ChatMessage, Thread
from main.management.commands.seed_demo import (
    CONVERSATION,
    DEMO_PASSWORD,
    DEMO_USERS,
    FOLLOWS,
)
from main.models import FollowersCount, LikePost, Post


class SeedDemoCommandTests(TestCase):
    def setUp(self):
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        self.enterContext(override_settings(MEDIA_ROOT=media.name, DEBUG=True))

    def run_command(self, *args):
        out = io.StringIO()
        call_command('seed_demo', *args, stdout=out)
        return out.getvalue()

    def test_creates_the_expected_demo_data(self):
        self.run_command()
        self.assertEqual(User.objects.count(), len(DEMO_USERS))
        self.assertEqual(Post.objects.count(), 2 * len(DEMO_USERS))
        self.assertEqual(FollowersCount.objects.count(), len(FOLLOWS))
        self.assertEqual(LikePost.objects.count(), 2 * Post.objects.count())
        self.assertEqual(Thread.objects.count(), 1)
        self.assertEqual(ChatMessage.objects.count(), len(CONVERSATION))
        self.assertTrue(User.objects.get(username='ada').profile.bio)

    def test_running_twice_does_not_duplicate_anything(self):
        self.run_command()
        output = self.run_command()
        self.assertIn('already present', output)
        self.assertEqual(User.objects.count(), len(DEMO_USERS))
        self.assertEqual(Post.objects.count(), 2 * len(DEMO_USERS))

    def test_reset_recreates_the_demo_data(self):
        self.run_command()
        first_ids = set(User.objects.values_list('id', flat=True))
        self.run_command('--reset')
        self.assertEqual(User.objects.count(), len(DEMO_USERS))
        self.assertEqual(Thread.objects.count(), 1)
        self.assertTrue(first_ids.isdisjoint(User.objects.values_list('id', flat=True)))

    def test_refuses_to_run_without_debug_unless_forced(self):
        with override_settings(DEBUG=False):
            with self.assertRaises(CommandError):
                self.run_command()
            self.assertEqual(User.objects.count(), 0)
            self.run_command('--force')
        self.assertEqual(User.objects.count(), len(DEMO_USERS))

    def test_demo_users_can_log_in_and_see_a_populated_feed(self):
        self.run_command()
        self.assertTrue(self.client.login(username='ada', password=DEMO_PASSWORD))
        response = self.client.get('/campus/')
        self.assertEqual(response.status_code, 200)
        self.assertGreater(len(response.context['posts']), 0)
