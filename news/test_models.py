import hashlib
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from news import sources, topics
from news.models import Article, Topic, hash_url


def make_article(**overrides):
    values = {
        'source': 'devto',
        'external_id': '1',
        'title': 'Learning Django',
        'url': 'https://example.com/learning-django',
        'published_at': timezone.now(),
        **overrides,
    }
    values.setdefault('url_hash', hash_url(values['url']))
    return Article.objects.create(**values)


class TopicConstantsTests(SimpleTestCase):
    def test_the_starting_topics(self):
        self.assertEqual(
            [slug for slug, _ in topics.TOPICS],
            ['web', 'python', 'devops', 'databases', 'security', 'ai', 'career'],
        )

    def test_every_topic_has_a_label(self):
        self.assertTrue(all(label for _, label in topics.TOPICS))


class SourceLabelTests(SimpleTestCase):
    def test_known_sources_have_readable_labels(self):
        expected = {
            'devto': 'DEV',
            'hackernews': 'Hacker News',
            'lobsters': 'Lobsters',
            'freecodecamp': 'freeCodeCamp',
        }
        for key, label in expected.items():
            with self.subTest(key=key):
                self.assertEqual(sources.label(key), label)

    def test_an_unknown_source_falls_back_to_its_key(self):
        self.assertEqual(sources.label('mystery'), 'mystery')


class HashUrlTests(SimpleTestCase):
    def test_it_is_the_sha256_of_the_url(self):
        url = 'https://example.com/a'
        self.assertEqual(hash_url(url), hashlib.sha256(url.encode()).hexdigest())
        self.assertEqual(len(hash_url(url)), 64)

    def test_different_urls_hash_differently(self):
        self.assertNotEqual(hash_url('https://example.com/a'), hash_url('https://example.com/b'))


class EnsureTopicsTests(TestCase):
    def test_it_creates_every_topic_and_returns_them_by_slug(self):
        found = topics.ensure_topics()
        self.assertEqual(Topic.objects.count(), len(topics.TOPICS))
        self.assertEqual(set(found), {slug for slug, _ in topics.TOPICS})
        self.assertEqual(found['python'].label, 'Python')

    def test_running_it_again_adds_nothing(self):
        topics.ensure_topics()
        topics.ensure_topics()
        self.assertEqual(Topic.objects.count(), len(topics.TOPICS))

    def test_an_existing_topic_keeps_its_label(self):
        Topic.objects.create(slug='web', label='Web development')
        found = topics.ensure_topics()
        self.assertEqual(found['web'].label, 'Web development')
        self.assertEqual(Topic.objects.count(), len(topics.TOPICS))


class ArticleTests(TestCase):
    def test_defaults(self):
        article = make_article()
        self.assertFalse(article.hidden)
        self.assertEqual((article.summary, article.image_url, article.author), ('', '', ''))
        self.assertIsNotNone(article.fetched_at)

    def test_it_is_shown_by_its_title(self):
        self.assertEqual(str(make_article(title='Why Rust?')), 'Why Rust?')

    def test_the_source_label_is_readable(self):
        self.assertEqual(make_article(source='hackernews').source_label, 'Hacker News')

    def test_a_source_cannot_have_the_same_external_id_twice(self):
        make_article()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                make_article(url='https://example.com/other')

    def test_two_sources_may_share_an_external_id(self):
        make_article(source='devto', external_id='42')
        make_article(source='lobsters', external_id='42', url='https://example.com/other')
        self.assertEqual(Article.objects.count(), 2)

    def test_the_same_url_cannot_be_stored_twice(self):
        make_article()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                make_article(source='lobsters')

    def test_newest_articles_come_first(self):
        now = timezone.now()
        older = make_article(external_id='1', published_at=now - timedelta(days=1))
        newer = make_article(external_id='2', url='https://example.com/two', published_at=now)
        self.assertEqual(list(Article.objects.all()), [newer, older])

    def test_visible_leaves_out_hidden_articles(self):
        shown = make_article(external_id='1')
        make_article(external_id='2', url='https://example.com/two', hidden=True)
        self.assertEqual(list(Article.objects.visible()), [shown])

    def test_an_article_can_have_several_topics(self):
        found = topics.ensure_topics()
        article = make_article()
        article.topics.add(found['python'], found['web'])
        self.assertEqual({topic.slug for topic in article.topics.all()}, {'python', 'web'})
        self.assertEqual(list(found['python'].articles.all()), [article])
