import io
import tempfile

from django.core.management import call_command
from django.test import TestCase, override_settings

from main.management.commands.seed_demo import DEMO_PASSWORD
from news.demo import DEMO_ARTICLES, DEMO_COMMENTS, DEMO_SOURCE
from news.models import Article, Comment
from points import rules
from points.models import XPAward

SLUGS = {article[0] for article in DEMO_ARTICLES}


def visible_comments(slug):
    return sum(1 for comment in DEMO_COMMENTS if comment[1] == slug and comment[5] == Comment.VISIBLE)


class SeedCommentsTests(TestCase):
    def setUp(self):
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        self.enterContext(override_settings(MEDIA_ROOT=media.name, DEBUG=True))
        self.run_command()
        self.docker = Article.objects.get(source=DEMO_SOURCE, external_id='docker-multistage')

    def run_command(self, *args):
        call_command('seed_demo', *args, stdout=io.StringIO())

    def login(self, username='ada'):
        self.assertTrue(self.client.login(username=username, password=DEMO_PASSWORD))

    def test_the_demo_conversations_are_created_on_demo_articles(self):
        self.assertEqual(Comment.objects.count(), len(DEMO_COMMENTS))
        self.assertEqual({c.article.source for c in Comment.objects.select_related('article')}, {DEMO_SOURCE})

    def test_every_demo_comment_passes_validation(self):
        for comment in Comment.objects.all():
            with self.subTest(pk=comment.pk):
                comment.full_clean()

    def test_running_twice_adds_nothing(self):
        before = list(Comment.objects.order_by('pk').values_list('pk', 'created_at'))
        self.run_command()
        self.assertEqual(list(Comment.objects.order_by('pk').values_list('pk', 'created_at')), before)

    def test_reset_recreates_the_conversations(self):
        before = set(Comment.objects.values_list('pk', flat=True))
        self.run_command('--reset')
        after = set(Comment.objects.values_list('pk', flat=True))
        self.assertEqual(len(after), len(DEMO_COMMENTS))
        self.assertTrue(before.isdisjoint(after))

    def test_demo_comments_earn_no_xp(self):
        self.assertEqual(XPAward.objects.filter(reason=rules.ARTICLE_COMMENTED).count(), 0)

    def test_comments_come_after_their_articles_and_replies_after_their_parents(self):
        for comment in Comment.objects.select_related('article', 'parent'):
            with self.subTest(pk=comment.pk):
                self.assertGreater(comment.created_at, comment.article.published_at)
                if comment.parent:
                    self.assertGreater(comment.created_at, comment.parent.created_at)

    def test_the_discussion_page_shows_the_thread_the_placeholder_and_no_trace_of_the_hidden_one(self):
        self.login()
        response = self.client.get(f'/news/{self.docker.pk}/')
        self.assertContains(response, 'Multi-stage builds took our image')
        self.assertContains(response, 'registry cache')
        self.assertContains(response, '[deleted]')
        self.assertContains(response, 'good example for a Python app')
        self.assertNotContains(response, 'Posted this by mistake')
        self.assertNotContains(response, 'Off-topic promotion')
        self.assertEqual(response.context['comment_count'], visible_comments('docker-multistage'))

    def test_home_cards_show_the_comment_counts(self):
        self.login()
        html = self.client.get('/').content.decode()
        count = visible_comments('docker-multistage')
        self.assertIn(f'aria-label="Discuss ({count} comments)"', html)
