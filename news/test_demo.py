from collections import Counter
from datetime import datetime, timedelta, timezone as dt_timezone

from django.test import SimpleTestCase
from django.utils import timezone

from news import sources, topics
from news.classify import classify
from news.demo import DEMO_COUNT, DemoProvider

NOW = datetime(2026, 12, 4, 12, 0, tzinfo=dt_timezone.utc)


class DemoProviderTests(SimpleTestCase):
    def setUp(self):
        self.provider = DemoProvider(now=NOW)
        self.items = self.provider.fetch()

    def test_it_identifies_itself_as_the_demo_source(self):
        self.assertEqual(self.provider.name, 'demo')
        self.assertEqual(sources.label('demo'), 'Demo')
        self.assertFalse(self.provider.requires_topic)

    def test_there_are_enough_articles_for_two_pages(self):
        self.assertEqual(len(self.items), DEMO_COUNT)
        self.assertGreater(DEMO_COUNT, 20)

    def test_ids_links_and_titles_are_unique(self):
        for field in ('external_id', 'url', 'title'):
            with self.subTest(field=field):
                values = [getattr(item, field) for item in self.items]
                self.assertEqual(len(set(values)), len(values))

    def test_links_only_go_to_the_reserved_example_domain(self):
        for item in self.items:
            with self.subTest(title=item.title):
                self.assertTrue(item.url.startswith('https://example.com/'))
                self.assertEqual(item.source, 'demo')

    def test_articles_are_in_the_past_newest_first_and_spread_over_several_days(self):
        times = [item.published_at for item in self.items]
        self.assertTrue(all(moment < NOW for moment in times))
        self.assertEqual(times, sorted(times, reverse=True))
        self.assertGreater(times[0] - times[-1], timedelta(days=3))

    def test_every_article_has_a_topic_and_every_topic_has_several_articles(self):
        found = [classify(item.tags, item.title) for item in self.items]
        self.assertTrue(all(found))
        counts = Counter(slug for slugs in found for slug in slugs)
        for slug, _ in topics.TOPICS:
            with self.subTest(topic=slug):
                self.assertGreaterEqual(counts[slug], 2)

    def test_some_cards_have_a_summary_or_an_author_and_some_do_not(self):
        for field in ('summary', 'author'):
            with self.subTest(field=field):
                filled = sum(1 for item in self.items if getattr(item, field))
                self.assertTrue(0 < filled < len(self.items))

    def test_the_articles_have_no_images(self):
        self.assertEqual({item.image_url for item in self.items}, {''})

    def test_without_a_fixed_time_it_counts_back_from_now(self):
        items = DemoProvider().fetch()
        self.assertTrue(all(item.published_at < timezone.now() for item in items))
