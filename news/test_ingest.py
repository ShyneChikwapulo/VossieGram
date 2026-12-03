from datetime import datetime, timedelta, timezone as dt_timezone
from unittest import mock

from django.test import TestCase, override_settings

from news import service, topics
from news.items import Item
from news.links import canonical_url
from news.models import Article, Topic, hash_url
from news.providers.base import ProviderError

PUBLISHED = datetime(2026, 12, 1, 9, 0, tzinfo=dt_timezone.utc)
NOW = datetime(2026, 12, 3, 12, 0, tzinfo=dt_timezone.utc)


def make_item(source='devto', **overrides):
    values = {
        'source': source,
        'external_id': '1',
        'title': 'Learning Django',
        'url': 'https://example.com/learning-django',
        'published_at': PUBLISHED,
        'tags': ('python',),
        **overrides,
    }
    return Item(**values)


class FakeProvider:
    def __init__(self, name, items=(), requires_topic=False, error=None):
        self.name = name
        self.items = list(items)
        self.requires_topic = requires_topic
        self.error = error

    def fetch(self):
        if self.error:
            raise self.error
        return list(self.items)


class IngestTestCase(TestCase):
    def run_ingest(self, *providers, now=NOW):
        results = service.ingest(list(providers), now=now)
        for result in results:
            self.assertEqual(
                result.fetched,
                result.skipped + result.duplicates + result.created + result.updated,
                f'{result.source}: every fetched item must be accounted for',
            )
        return results


class IngestCreateTests(IngestTestCase):
    def test_it_creates_an_article_with_its_topics(self):
        item = make_item(summary='A summary', image_url='https://example.com/i.png', author='Ada', tags=('python', 'web'))
        [result] = self.run_ingest(FakeProvider('devto', [item]))
        article = Article.objects.get()
        self.assertEqual(
            (article.source, article.external_id, article.title, article.url),
            ('devto', '1', 'Learning Django', 'https://example.com/learning-django'),
        )
        self.assertEqual((article.summary, article.image_url, article.author), ('A summary', 'https://example.com/i.png', 'Ada'))
        self.assertEqual(article.published_at, PUBLISHED)
        self.assertEqual(article.fetched_at, NOW)
        self.assertEqual(article.url_hash, hash_url(canonical_url('https://example.com/learning-django')))
        self.assertFalse(article.hidden)
        self.assertEqual({topic.slug for topic in article.topics.all()}, {'python', 'web'})
        self.assertEqual((result.source, result.fetched, result.created, result.updated), ('devto', 1, 1, 0))
        self.assertTrue(result.ok)

    def test_every_topic_exists_afterwards(self):
        self.run_ingest(FakeProvider('devto', []))
        self.assertEqual(Topic.objects.count(), len(topics.TOPICS))

    def test_results_come_back_one_per_provider_in_order(self):
        results = self.run_ingest(
            FakeProvider('devto', [make_item('devto')]),
            FakeProvider('lobsters', [make_item('lobsters', external_id='9', url='https://example.com/x')]),
        )
        self.assertEqual([result.source for result in results], ['devto', 'lobsters'])

    def test_with_nothing_to_ingest_there_is_nothing_to_report(self):
        self.assertEqual(self.run_ingest(), [])

    def test_a_topic_is_only_demanded_from_sources_that_need_one(self):
        hackernews = FakeProvider('hackernews', requires_topic=True, items=[
            make_item('hackernews', external_id='1', title='Show HN: my cat', url='https://example.com/cat', tags=()),
            make_item('hackernews', external_id='2', title='Postgres 17 is out', url='https://example.com/pg', tags=()),
        ])
        devto = FakeProvider('devto', [
            make_item('devto', external_id='3', title='A story', url='https://example.com/story', tags=()),
        ])
        hn_result, devto_result = self.run_ingest(hackernews, devto)
        self.assertEqual({article.title for article in Article.objects.all()}, {'Postgres 17 is out', 'A story'})
        self.assertEqual((hn_result.fetched, hn_result.skipped, hn_result.created), (2, 1, 1))
        self.assertEqual((devto_result.skipped, devto_result.created), (0, 1))
        self.assertEqual(list(Article.objects.get(title='A story').topics.all()), [])


class IngestUpdateTests(IngestTestCase):
    def test_running_again_updates_instead_of_duplicating(self):
        self.run_ingest(FakeProvider('devto', [make_item(title='Old title')]))
        later = NOW + timedelta(hours=1)
        [result] = self.run_ingest(FakeProvider('devto', [make_item(title='New title', summary='More')]), now=later)
        article = Article.objects.get()
        self.assertEqual((article.title, article.summary, article.fetched_at), ('New title', 'More', later))
        self.assertEqual((result.created, result.updated), (0, 1))

    def test_a_hidden_article_stays_hidden(self):
        self.run_ingest(FakeProvider('devto', [make_item()]))
        Article.objects.update(hidden=True)
        self.run_ingest(FakeProvider('devto', [make_item(title='Edited')]))
        article = Article.objects.get()
        self.assertTrue(article.hidden)
        self.assertEqual(article.title, 'Edited')

    def test_topics_are_refreshed(self):
        self.run_ingest(FakeProvider('devto', [make_item(title='A story', tags=('python',))]))
        self.run_ingest(FakeProvider('devto', [make_item(title='A story', tags=('css',))]))
        self.assertEqual({topic.slug for topic in Article.objects.get().topics.all()}, {'web'})

    def test_a_changed_link_is_applied_when_it_is_free(self):
        self.run_ingest(FakeProvider('devto', [make_item(url='https://example.com/a')]))
        self.run_ingest(FakeProvider('devto', [make_item(url='https://example.com/b')]))
        article = Article.objects.get()
        self.assertEqual(article.url, 'https://example.com/b')
        self.assertEqual(article.url_hash, hash_url(canonical_url('https://example.com/b')))

    def test_a_changed_link_that_belongs_to_another_article_is_left_alone(self):
        self.run_ingest(FakeProvider('devto', [
            make_item(external_id='1', url='https://example.com/a'),
            make_item(external_id='2', url='https://example.com/b'),
        ]))
        self.run_ingest(FakeProvider('devto', [make_item(external_id='1', url='https://example.com/b', title='Renamed')]))
        article = Article.objects.get(external_id='1')
        self.assertEqual((article.title, article.url), ('Renamed', 'https://example.com/a'))
        self.assertEqual(Article.objects.count(), 2)


class IngestDuplicateTests(IngestTestCase):
    def test_the_same_link_from_two_sources_is_one_article_owned_by_the_first(self):
        first = FakeProvider('devto', [make_item('devto', external_id='1', url='https://www.example.com/post/?utm_source=x')])
        second = FakeProvider('lobsters', [make_item('lobsters', external_id='9', url='http://example.com/post#top')])
        devto_result, lobsters_result = self.run_ingest(first, second)
        self.assertEqual(Article.objects.get().source, 'devto')
        self.assertEqual((devto_result.created, lobsters_result.created, lobsters_result.duplicates), (1, 0, 1))

    def test_a_cross_post_is_matched_to_its_original_through_the_canonical_address(self):
        cross_post = make_item('devto', external_id='1', url='https://dev.to/ada/post', canonical_url='https://blog.example.org/original')
        original = make_item('hackernews', external_id='7', url='https://blog.example.org/original/')
        self.run_ingest(FakeProvider('devto', [cross_post]), FakeProvider('hackernews', [original]))
        self.assertEqual(Article.objects.get().source, 'devto')

    def test_a_link_already_stored_under_another_source_is_not_added_again(self):
        self.run_ingest(FakeProvider('devto', [make_item('devto')]))
        [result] = self.run_ingest(FakeProvider('lobsters', [make_item('lobsters', external_id='9')]))
        self.assertEqual(Article.objects.get().source, 'devto')
        self.assertEqual((result.created, result.duplicates), (0, 1))

    def test_the_same_story_twice_in_one_feed_counts_once(self):
        [result] = self.run_ingest(FakeProvider('devto', [make_item(), make_item()]))
        self.assertEqual(Article.objects.count(), 1)
        self.assertEqual((result.created, result.duplicates), (1, 1))


class IngestRobustnessTests(IngestTestCase):
    def test_a_failing_source_does_not_stop_the_others(self):
        broken = FakeProvider('devto', error=ProviderError('request failed (Timeout)'))
        working = FakeProvider('lobsters', [make_item('lobsters', external_id='9', url='https://example.com/x')])
        with self.assertLogs('news.service', level='WARNING') as logs:
            failed, ok = self.run_ingest(broken, working)
        self.assertFalse(failed.ok)
        self.assertEqual((failed.error, failed.fetched), ('request failed (Timeout)', 0))
        self.assertTrue(ok.ok)
        self.assertEqual((ok.created, Article.objects.count()), (1, 1))
        self.assertIn('devto', ' '.join(logs.output))

    def test_an_unexpected_error_is_contained_and_logged(self):
        broken = FakeProvider('devto', error=RuntimeError('boom with details'))
        working = FakeProvider('lobsters', [make_item('lobsters', external_id='9', url='https://example.com/x')])
        with self.assertLogs('news.service', level='ERROR'):
            failed, ok = self.run_ingest(broken, working)
        self.assertEqual(failed.error, 'unexpected error (RuntimeError)')
        self.assertEqual(ok.created, 1)

    def test_unusable_items_are_skipped_and_oversized_fields_are_cut(self):
        good = make_item(
            external_id='1', url='https://example.com/ok', title='a' * 400, author='x' * 150,
            image_url='https://example.com/' + 'i' * 2000,
        )
        bad = [
            make_item(external_id='2', url='javascript:alert(1)'),
            make_item(external_id='3', url='https://example.com/' + 'p' * 2000),
            make_item(external_id='z' * 101, url='https://example.com/id'),
            make_item(external_id='5', url='https://example.com/blank', title='   '),
        ]
        [result] = self.run_ingest(FakeProvider('devto', [good, *bad]))
        self.assertEqual((result.fetched, result.skipped, result.created), (5, 4, 1))
        article = Article.objects.get()
        self.assertEqual(len(article.title), 300)
        self.assertTrue(article.title.endswith('…'))
        self.assertEqual(len(article.author), 100)
        self.assertEqual(article.image_url, '')


class DefaultProviderTests(IngestTestCase):
    def names(self):
        return [provider.name for provider in service.default_providers()]

    def test_by_default_every_source_is_used_in_priority_order(self):
        self.assertEqual(self.names(), ['devto', 'freecodecamp', 'lobsters', 'hackernews'])

    def test_the_setting_chooses_the_sources_but_not_their_order(self):
        with override_settings(NEWS_SOURCES=['hackernews', 'devto']):
            self.assertEqual(self.names(), ['devto', 'hackernews'])

    def test_unknown_names_are_ignored_and_an_empty_setting_means_none(self):
        with override_settings(NEWS_SOURCES=['lobsters', 'mystery']):
            self.assertEqual(self.names(), ['lobsters'])
        with override_settings(NEWS_SOURCES=[]):
            self.assertEqual(self.names(), [])

    def test_ingest_uses_the_default_providers_when_none_are_given(self):
        fake = FakeProvider('devto', [make_item()])
        with mock.patch('news.service.default_providers', return_value=[fake]):
            [result] = service.ingest(now=NOW)
        self.assertEqual(result.created, 1)
