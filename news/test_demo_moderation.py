import shutil
import tempfile
from io import StringIO

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings

from news import demo, moderation
from news.models import Report

USERNAMES = {'ada', 'kofi', 'thandi', 'miguel'}


class DemoReportDataTests(SimpleTestCase):
    def test_reports_refer_to_real_things_and_follow_the_rules(self):
        comments = {comment[0]: comment for comment in demo.DEMO_COMMENTS}
        articles = {article[0] for article in demo.DEMO_ARTICLES}
        reasons = {value for value, _ in Report.REASONS}
        for reporter, kind, key, reason, details in demo.DEMO_REPORTS:
            with self.subTest(reporter=reporter, key=key):
                self.assertIn(reporter, USERNAMES)
                self.assertIn(reason, reasons)
                self.assertLessEqual(len(details), Report.DETAILS_LENGTH)
                if kind == 'comment':
                    self.assertEqual(comments[key][5], 'visible')
                    self.assertNotEqual(comments[key][2], reporter)
                else:
                    self.assertEqual(kind, 'article')
                    self.assertIn(key, articles)


class SeedModerationTests(TestCase):
    def setUp(self):
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, ignore_errors=True)
        overrides = override_settings(MEDIA_ROOT=media, DEBUG=True)
        overrides.enable()
        self.addCleanup(overrides.disable)

    def seed(self, *args):
        call_command('seed_demo', *args, stdout=StringIO())

    def queue(self):
        return [(case.kind, case.count) for case in moderation.open_cases()]

    def moderators(self):
        return [user.username for user in User.objects.all() if moderation.can_moderate(user)]

    def test_ada_is_the_demo_moderator(self):
        self.seed()
        self.assertEqual(self.moderators(), ['ada'])

    def test_the_queue_has_something_to_show(self):
        self.seed()
        self.assertEqual(self.queue(), [('comment', 2), ('article', 1)])

    def test_running_again_adds_nothing(self):
        self.seed()
        total = Report.objects.count()
        self.seed()
        self.assertEqual(Report.objects.count(), total)
        self.assertEqual(self.queue(), [('comment', 2), ('article', 1)])

    def test_running_again_does_not_reopen_what_was_dealt_with(self):
        self.seed()
        for case in moderation.open_cases():
            moderation.hide(User.objects.get(username='ada'), case.kind, case.target.pk)
        self.seed()
        self.assertEqual(self.queue(), [])

    def test_reset_brings_the_queue_back(self):
        self.seed()
        for case in moderation.open_cases():
            moderation.dismiss(User.objects.get(username='ada'), case.kind, case.target.pk)
        self.seed('--reset')
        self.assertEqual(self.queue(), [('comment', 2), ('article', 1)])

    @override_settings(DEBUG=False)
    def test_a_forced_seed_without_debug_makes_no_moderator(self):
        self.seed('--force')
        self.assertEqual(self.moderators(), [])
