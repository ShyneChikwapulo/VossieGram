import io
import tempfile

from django.core.management import call_command
from django.test import TestCase, override_settings

from main.management.commands.seed_demo import DEMO_PASSWORD
from news.demo import DEMO_COUNT, DEMO_SOURCE
from news.models import Article
from news.test_home import make_article


class SeedDemoNewsTests(TestCase):
    def setUp(self):
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        self.enterContext(override_settings(MEDIA_ROOT=media.name, DEBUG=True))
        self.first_output = self.run_command()

    def run_command(self, *args):
        out = io.StringIO()
        call_command('seed_demo', *args, stdout=out)
        return out.getvalue()

    def demo(self):
        return Article.objects.filter(source=DEMO_SOURCE)

    def test_it_creates_the_demo_articles_and_says_so(self):
        self.assertEqual(self.demo().count(), DEMO_COUNT)
        self.assertIn('Demo news articles', self.first_output)

    def test_running_twice_adds_nothing_and_keeps_the_publication_times(self):
        before = {article.pk: article.published_at for article in self.demo()}
        self.run_command()
        self.assertEqual({article.pk: article.published_at for article in self.demo()}, before)

    def test_reset_recreates_the_demo_articles_but_leaves_real_ones_alone(self):
        real = make_article(title='A real one', source='devto')
        before = set(self.demo().values_list('pk', flat=True))
        self.run_command('--reset')
        after = set(self.demo().values_list('pk', flat=True))
        self.assertEqual(len(after), DEMO_COUNT)
        self.assertTrue(before.isdisjoint(after))
        self.assertTrue(Article.objects.filter(pk=real.pk).exists())

    def test_demo_users_see_a_full_first_page_and_a_second_one(self):
        self.assertTrue(self.client.login(username='ada', password=DEMO_PASSWORD))
        first = self.client.get('/')
        self.assertEqual(len(first.context['page']), 20)
        self.assertEqual(len(self.client.get('/', {'page': 2}).context['page']), DEMO_COUNT - 20)

    def test_every_topic_filter_has_demo_articles(self):
        self.assertTrue(self.client.login(username='ada', password=DEMO_PASSWORD))
        tabs = self.client.get('/').context['tabs']
        self.assertEqual(tabs[0]['count'], DEMO_COUNT)
        for tab in tabs[1:]:
            with self.subTest(topic=tab['label']):
                self.assertGreaterEqual(tab['count'], 2)
