import json
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from news import sources
from news.providers import lobsters
from news.providers.base import ProviderError
from news.providers.lobsters import LobstersProvider

FIXTURES = Path(__file__).parent / 'tests' / 'fixtures'


def load(name):
    return json.loads((FIXTURES / name).read_text())


class LobstersParseTests(SimpleTestCase):
    def setUp(self):
        self.provider = LobstersProvider()
        self.records = load('lobsters_hottest.json')

    def parse(self, index=0, **changes):
        return self.provider.parse({**self.records[index], **changes})

    def test_it_identifies_itself(self):
        self.assertEqual(self.provider.name, 'lobsters')
        self.assertEqual(sources.label(self.provider.name), 'Lobsters')

    def test_it_does_not_need_a_topic_because_everything_there_is_software(self):
        self.assertFalse(self.provider.requires_topic)

    def test_a_real_story_is_mapped(self):
        item = self.parse(0)
        self.assertEqual(item.source, 'lobsters')
        self.assertEqual(item.external_id, 'ysw16u')
        self.assertEqual(
            item.title,
            'NSA Advises Immediate Transition to Post-Quantum Cryptography to Protect National Security',
        )
        self.assertTrue(item.url.startswith('https://www.nsa.gov/Press-Room/'))
        # The source gives the time with a UTC offset; it is the same moment in UTC.
        self.assertEqual(item.published_at, datetime(2026, 12, 2, 16, 29, 47, 376000, tzinfo=timezone.utc))
        self.assertEqual(item.tags, ('cryptography', 'security'))
        self.assertEqual((item.summary, item.image_url, item.canonical_url), ('', '', ''))

    def test_the_submitter_is_the_author_only_when_they_wrote_it(self):
        self.assertEqual(self.parse(0).author, '')        # user_is_author is false
        self.assertEqual(self.parse(2).author, 'thombles')  # user_is_author is true

    def test_the_submitter_may_arrive_as_a_profile_object(self):
        item = self.parse(2, submitter_user={'username': 'thombles', 'avatar_url': '/avatars/x.png'})
        self.assertEqual(item.author, 'thombles')

    def test_release_announcements_are_skipped(self):
        self.assertIsNone(self.parse(5))
        self.assertIsNone(self.parse(0, tags=['Release']))

    def test_text_only_posts_without_a_link_are_skipped(self):
        for url in ('', None):
            with self.subTest(url=url):
                self.assertIsNone(self.parse(0, url=url))

    def test_a_submitters_note_becomes_the_summary(self):
        item = self.parse(0, description_plain='', description='<p>Hello &amp; welcome</p>')
        self.assertEqual(item.summary, 'Hello & welcome')
        item = self.parse(0, description_plain='  A short   note ')
        self.assertEqual(item.summary, 'A short note')

    def test_long_notes_are_cut(self):
        item = self.parse(0, description_plain='word ' * 200)
        self.assertLessEqual(len(item.summary), 300)
        self.assertTrue(item.summary.endswith('…'))

    def test_a_story_missing_an_essential_field_is_skipped(self):
        for field in ('short_id', 'title', 'url', 'created_at'):
            with self.subTest(field=field):
                self.assertIsNone(self.parse(0, **{field: None}))
        self.assertIsNone(self.parse(0, title='   '))

    def test_unreadable_dates_are_skipped(self):
        for value in ('not a date', '2026-13-45T00:00:00Z', 12345):
            with self.subTest(value=value):
                self.assertIsNone(self.parse(0, created_at=value))

    def test_links_must_be_http(self):
        for url in ('javascript:alert(1)', 'ftp://example.com/a', 'example.com/a'):
            with self.subTest(url=url):
                self.assertIsNone(self.parse(0, url=url))

    def test_tags_are_trimmed_and_lower_cased_and_anything_else_is_ignored(self):
        self.assertEqual(self.parse(0, tags=[' Python ', '', 'WEB']).tags, ('python', 'web'))
        for value in (None, 'python', 7):
            with self.subTest(value=value):
                self.assertEqual(self.parse(0, tags=value).tags, ())


class LobstersFetchTests(SimpleTestCase):
    def setUp(self):
        self.provider = LobstersProvider()
        self.records = load('lobsters_hottest.json')

    def fetch_with(self, **kwargs):
        with mock.patch('news.providers.lobsters.get_json', **kwargs) as get_json:
            return self.provider.fetch(), get_json

    def test_fetch_returns_the_publishable_stories_in_order(self):
        items, _ = self.fetch_with(return_value=self.records)
        self.assertEqual(
            [item.external_id for item in items],
            ['ysw16u', 'mvjmqo', 'pyhph5', 'cytisv', '7d5wao', 'seegdh', 'ltlc5f'],
        )

    def test_it_reads_the_hottest_page(self):
        _, get_json = self.fetch_with(return_value=self.records)
        get_json.assert_called_once_with('https://lobste.rs/hottest.json')

    def test_entries_that_are_not_objects_are_ignored(self):
        items, _ = self.fetch_with(return_value=[self.records[0], 'oops', None, 7, self.records[2]])
        self.assertEqual([item.external_id for item in items], ['ysw16u', 'pyhph5'])

    def test_a_reply_that_is_not_a_list_is_an_error(self):
        with self.assertRaises(ProviderError):
            self.fetch_with(return_value={'error': 'not found'})

    def test_source_errors_are_passed_on(self):
        with self.assertRaises(ProviderError):
            self.fetch_with(side_effect=ProviderError('request failed (Timeout)'))
