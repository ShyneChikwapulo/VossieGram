import io
import tempfile

from django.core.management import call_command
from django.test import TestCase, override_settings

from main.management.commands.seed_demo import DEMO_PASSWORD
from news.demo import DEMO_ARTICLES, DEMO_SAVES, DEMO_SOURCE, DEMO_VOTES
from news.models import Article, ArticleVote, Bookmark
from points import rules
from points.models import XPAward

TITLES = {slug: title for slug, title, *_ in DEMO_ARTICLES}


class SeedEngagementTests(TestCase):
    def setUp(self):
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        self.enterContext(override_settings(MEDIA_ROOT=media.name, DEBUG=True))
        self.run_command()

    def run_command(self, *args):
        call_command('seed_demo', *args, stdout=io.StringIO())

    def counters(self):
        return {a.external_id: (a.upvotes, a.downvotes) for a in Article.objects.filter(source=DEMO_SOURCE)}

    def snapshot(self):
        return self.counters(), ArticleVote.objects.count(), Bookmark.objects.count()

    def titles(self, response):
        return [article.title for article in response.context['page']]

    def test_the_counters_match_the_demo_votes(self):
        counters = self.counters()
        for slug, by_direction in DEMO_VOTES.items():
            with self.subTest(slug=slug):
                expected = (len(by_direction.get('up', ())), len(by_direction.get('down', ())))
                self.assertEqual(counters[slug], expected)

    def test_the_counters_always_match_the_vote_rows(self):
        for article in Article.objects.filter(source=DEMO_SOURCE):
            with self.subTest(slug=article.external_id):
                self.assertEqual(article.upvotes, article.votes.filter(value=ArticleVote.UP).count())
                self.assertEqual(article.downvotes, article.votes.filter(value=ArticleVote.DOWN).count())

    def test_demo_votes_do_not_award_xp(self):
        self.assertEqual(XPAward.objects.filter(reason=rules.ARTICLE_VOTED).count(), 0)

    def test_running_twice_changes_nothing(self):
        before = self.snapshot()
        self.run_command()
        self.assertEqual(self.snapshot(), before)

    def test_reset_recreates_the_votes_with_the_same_counters(self):
        before = self.snapshot()
        self.run_command('--reset')
        self.assertEqual(self.snapshot(), before)

    def test_hot_differs_from_new_on_the_demo_data(self):
        self.assertTrue(self.client.login(username='ada', password=DEMO_PASSWORD))
        hot = self.titles(self.client.get('/'))
        new = self.titles(self.client.get('/', {'sort': 'new'}))
        self.assertEqual(hot[0], TITLES['docker-multistage'])
        self.assertEqual(new[0], TITLES['py-venv'])

    def test_the_downvoted_demo_article_ends_up_last_in_hot(self):
        self.assertTrue(self.client.login(username='ada', password=DEMO_PASSWORD))
        second_page = self.titles(self.client.get('/', {'page': 2}))
        self.assertEqual(second_page[-1], TITLES['css-grid'])

    def test_saved_pages_show_the_demo_saves(self):
        for username, slugs in DEMO_SAVES.items():
            with self.subTest(username=username):
                self.client.logout()
                self.assertTrue(self.client.login(username=username, password=DEMO_PASSWORD))
                saved = {bookmark.article.title for bookmark in self.client.get('/saved/').context['page']}
                self.assertEqual(saved, {TITLES[slug] for slug in slugs})
