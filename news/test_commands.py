import io
from datetime import datetime, timezone as dt_timezone
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from news import service
from news.items import Item
from news.models import Article
from news.providers.base import ProviderError

PUBLISHED = datetime(2026, 12, 1, 9, 0, tzinfo=dt_timezone.utc)


def story(source, number, **overrides):
    values = {
        'source': source,
        'external_id': str(number),
        'title': f'Story {number}',
        'url': f'https://example.com/{source}/{number}',
        'published_at': PUBLISHED,
        'tags': ('python',),
        **overrides,
    }
    return Item(**values)


def fake_source(name, items=(), error=None):
    class Fake:
        requires_topic = False

        def fetch(self):
            if error:
                raise error
            return list(items)

    Fake.name = name
    return Fake


class CommandTestCase(TestCase):
    def use_sources(self, *classes):
        self.enterContext(mock.patch.object(service, 'PROVIDER_CLASSES', classes))

    def run_command(self, name, *args):
        out, err = io.StringIO(), io.StringIO()
        call_command(name, *args, stdout=out, stderr=err)
        return out.getvalue(), err.getvalue()


class FetchNewsTests(CommandTestCase):
    def setUp(self):
        self.devto = fake_source('devto', [story('devto', 1), story('devto', 2)])
        self.lobsters = fake_source('lobsters', [story('lobsters', 1)])
        self.use_sources(self.devto, self.lobsters)

    def test_it_stores_the_articles_and_reports_each_source(self):
        out, err = self.run_command('fetch_news')
        self.assertIn('ok    devto: 2 fetched, 2 created, 0 updated, 0 duplicates, 0 skipped', out)
        self.assertIn('ok    lobsters: 1 fetched, 1 created, 0 updated, 0 duplicates, 0 skipped', out)
        self.assertIn('Done: 2 of 2 sources succeeded.', out)
        self.assertEqual(err, '')
        self.assertEqual(Article.objects.count(), 3)

    def test_a_second_run_updates_instead_of_duplicating(self):
        self.run_command('fetch_news')
        out, _ = self.run_command('fetch_news')
        self.assertIn('ok    devto: 2 fetched, 0 created, 2 updated', out)
        self.assertEqual(Article.objects.count(), 3)

    def test_a_failing_source_is_reported_but_the_run_still_succeeds(self):
        failing = fake_source('lobsters', error=ProviderError('request failed (Timeout)'))
        self.use_sources(self.devto, failing)
        with self.assertLogs('news.service', level='WARNING'):
            out, err = self.run_command('fetch_news')
        self.assertIn('FAIL  lobsters: request failed (Timeout)', err)
        self.assertIn('Done: 1 of 2 sources succeeded.', out)
        self.assertEqual(Article.objects.count(), 2)

    def test_every_source_failing_is_an_error_so_a_scheduler_notices(self):
        error = ProviderError('request failed (Timeout)')
        self.use_sources(fake_source('devto', error=error), fake_source('lobsters', error=error))
        with self.assertLogs('news.service', level='WARNING'):
            with self.assertRaisesMessage(CommandError, 'every source failed'):
                self.run_command('fetch_news')

    def test_with_no_sources_enabled_it_says_so_and_does_nothing(self):
        with override_settings(NEWS_SOURCES=[]):
            out, _ = self.run_command('fetch_news')
        self.assertIn('No news sources are enabled.', out)
        self.assertEqual(Article.objects.count(), 0)

    def test_the_source_option_limits_the_run(self):
        out, _ = self.run_command('fetch_news', '--source', 'devto')
        self.assertIn('devto', out)
        self.assertNotIn('lobsters', out)
        self.assertEqual(Article.objects.count(), 2)

    def test_the_source_option_can_be_repeated(self):
        out, _ = self.run_command('fetch_news', '--source', 'devto', '--source', 'lobsters')
        self.assertIn('Done: 2 of 2 sources succeeded.', out)

    def test_an_unknown_source_is_refused_and_the_choices_are_listed(self):
        with self.assertRaises(CommandError) as caught:
            self.run_command('fetch_news', '--source', 'mystery')
        self.assertIn('mystery', str(caught.exception))
        self.assertIn('devto, lobsters', str(caught.exception))
        self.assertEqual(Article.objects.count(), 0)

    def test_a_source_that_is_switched_off_is_not_run_by_asking_for_it(self):
        with override_settings(NEWS_SOURCES=['devto']):
            with self.assertRaisesMessage(CommandError, 'NEWS_SOURCES'):
                self.run_command('fetch_news', '--source', 'lobsters')
        self.assertEqual(Article.objects.count(), 0)


class NewsSmokeTests(CommandTestCase):
    def test_it_reports_each_source_without_storing_anything(self):
        self.use_sources(
            fake_source('devto', [story('devto', 1), story('devto', 2)]),
            fake_source('lobsters', [story('lobsters', 1, tags=())]),
        )
        out, err = self.run_command('news_smoke')
        self.assertIn('ok    devto: 2 articles (2 with a topic), first: Story 1', out)
        self.assertIn('ok    lobsters: 1 articles (0 with a topic), first: Story 1', out)
        self.assertEqual(err, '')
        self.assertEqual(Article.objects.count(), 0)

    def test_it_checks_every_source_even_ones_switched_off(self):
        self.use_sources(fake_source('devto', [story('devto', 1)]))
        with override_settings(NEWS_SOURCES=[]):
            out, _ = self.run_command('news_smoke')
        self.assertIn('ok    devto', out)

    def test_a_source_that_returns_nothing_is_a_failure(self):
        self.use_sources(fake_source('devto', []))
        with self.assertRaisesMessage(CommandError, '1 source(s) failed: devto'):
            self.run_command('news_smoke')

    def test_failures_are_reported_and_the_other_sources_are_still_checked(self):
        self.use_sources(
            fake_source('devto', error=ProviderError('request failed (Timeout)')),
            fake_source('hackernews', error=RuntimeError('boom')),
            fake_source('lobsters', [story('lobsters', 1)]),
        )
        out, err = io.StringIO(), io.StringIO()
        with self.assertRaisesMessage(CommandError, '2 source(s) failed: devto, hackernews'):
            call_command('news_smoke', stdout=out, stderr=err)
        self.assertIn('FAIL  devto: ProviderError: request failed (Timeout)', err.getvalue())
        self.assertIn('FAIL  hackernews: RuntimeError: boom', err.getvalue())
        self.assertIn('ok    lobsters', out.getvalue())

    def test_control_characters_in_titles_never_reach_the_terminal(self):
        evil = story('devto', 1, title='Evil \x1b[31mred\x1b[0m\x07 title')
        self.use_sources(fake_source('devto', [evil]))
        out, _ = self.run_command('news_smoke')
        self.assertNotIn('\x1b', out)
        self.assertNotIn('\x07', out)

    def test_long_titles_are_cut(self):
        self.use_sources(fake_source('devto', [story('devto', 1, title='x' * 200)]))
        out, _ = self.run_command('news_smoke')
        self.assertIn('x' * 79 + '…', out)
        self.assertNotIn('x' * 80, out)
