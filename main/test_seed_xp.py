import io
import tempfile

from django.core.management import call_command
from django.test import TestCase, override_settings

from main.management.commands.seed_demo import DEMO_PASSWORD
from main.models import LikePost, Post
from points import levels, rules, services
from points.models import XPAward


class SeedDemoXPTests(TestCase):
    def setUp(self):
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        self.enterContext(override_settings(MEDIA_ROOT=media.name, DEBUG=True))
        self.run_command()

    def run_command(self, *args):
        call_command('seed_demo', *args, stdout=io.StringIO())

    def board(self, **kwargs):
        return {entry.user.username: entry.xp for entry in services.leaderboard(limit=10, **kwargs)}

    def test_posts_and_likes_earn_xp_with_the_same_keys_as_the_real_views(self):
        expected = set()
        for post in Post.objects.all():
            expected.add(f'post:{post.pk}')
            for like in LikePost.objects.filter(post=post).exclude(user=post.user):
                expected.add(f'like:{post.pk}:{like.user_id}')
        actual = set(
            XPAward.objects.exclude(key__startswith='seed-history:').values_list('key', flat=True)
        )
        self.assertEqual(actual, expected)

    def test_likes_pay_the_author_not_the_liker(self):
        for award in XPAward.objects.filter(reason=rules.LIKE_RECEIVED):
            _, post_id, liker_id = award.key.split(':')
            post = Post.objects.get(pk=post_id)
            self.assertEqual(award.user_id, post.user_id)
            self.assertNotEqual(str(award.user_id), liker_id)

    def test_older_activity_gives_a_spread_of_all_time_totals_and_levels(self):
        totals = self.board()
        self.assertGreater(totals['thandi'], totals['kofi'])
        self.assertGreater(totals['kofi'], totals['ada'])
        self.assertGreater(totals['ada'], totals['miguel'])
        self.assertGreater(len({levels.level_for(xp) for xp in totals.values()}), 1)

    def test_this_weeks_board_only_counts_the_recent_activity(self):
        recent = (
            2 * rules.RULES[rules.POST_CREATED].amount
            + 4 * rules.RULES[rules.LIKE_RECEIVED].amount
        )
        week = self.board(since=services.week_start())
        self.assertEqual(week, {name: recent for name in ('ada', 'kofi', 'thandi', 'miguel')})

    def test_running_twice_does_not_duplicate_xp(self):
        before = XPAward.objects.count()
        self.assertGreater(before, 0)
        self.run_command()
        self.assertEqual(XPAward.objects.count(), before)

    def test_reset_recreates_the_xp_without_leaving_old_awards(self):
        before = XPAward.objects.count()
        self.assertGreater(before, 0)
        self.run_command('--reset')
        self.assertEqual(XPAward.objects.count(), before)

    def test_the_leaderboard_page_shows_the_demo_users(self):
        self.client.login(username='ada', password=DEMO_PASSWORD)
        response = self.client.get('/leaderboard/', {'period': 'all'})
        names = [row['user'].username for row in response.context['rows']]
        self.assertEqual(names, ['thandi', 'kofi', 'ada', 'miguel'])
