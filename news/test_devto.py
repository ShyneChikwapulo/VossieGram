import json
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from news import sources
from news.providers import devto
from news.providers.base import ProviderError
from news.providers.devto import DevToProvider

FIXTURES = Path(__file__).parent / 'tests' / 'fixtures'


def load(name):
    return json.loads((FIXTURES / name).read_text())


class DevToParseTests(SimpleTestCase):
    def setUp(self):
        self.provider = DevToProvider()
        self.records = load('devto_articles.json')

    def parse(self, index=0, **changes):
        return self.provider.parse({**self.records[index], **changes})

    def test_it_identifies_itself(self):
        self.assertEqual(self.provider.name, 'devto')
        self.assertEqual(sources.label(self.provider.name), 'DEV')
        self.assertFalse(self.provider.requires_topic)

    def test_a_real_article_is_mapped(self):
        item = self.parse(0)
        self.assertEqual(item.source, 'devto')
        self.assertEqual(item.external_id, '5146876')
        self.assertEqual(item.title, 'Everyone Can Code Now: 8 Tips for Becoming a Senior Developer in the AI Era')
        self.assertEqual(
            item.url,
            'https://dev.to/sylwia-lask/everyone-can-code-now-8-tips-for-becoming-a-senior-developer-in-the-ai-era-3ig8',
        )
        self.assertEqual(item.canonical_url, item.url)
        self.assertTrue(item.summary.startswith("There's a lot of talk about how AI is changing the job market"))
        self.assertEqual(item.image_url, self.records[0]['cover_image'])
        self.assertEqual(item.author, 'Sylwia Laskowska')
        self.assertEqual(item.published_at, datetime(2026, 11, 30, 8, 33, 45, tzinfo=timezone.utc))
        self.assertEqual(item.tags, ('discuss', 'career', 'leadership', 'beginners'))

    def test_a_cross_post_keeps_its_own_page_and_remembers_the_original(self):
        item = self.parse(2)
        self.assertTrue(item.url.startswith('https://dev.to/hiper2d/'))
        self.assertEqual(item.canonical_url, 'https://azelianouski.dev/post/users-multiple-accounts-ai/')
        self.assertEqual(item.dedupe_url, 'https://azelianouski.dev/post/users-multiple-accounts-ai/')

    def test_padded_descriptions_are_tidied(self):
        item = self.parse(3)
        self.assertNotIn('  ', item.summary)
        self.assertTrue(item.summary.startswith('Hoi hoi!'))

    def test_long_descriptions_are_cut(self):
        item = self.parse(0, description='word ' * 200)
        self.assertLessEqual(len(item.summary), 300)
        self.assertTrue(item.summary.endswith('…'))

    def test_markup_in_descriptions_is_removed(self):
        item = self.parse(0, description='<b>Bold</b> &amp; <i>italic</i>')
        self.assertEqual(item.summary, 'Bold & italic')

    def test_chatter_threads_are_skipped(self):
        self.assertIsNone(self.parse(1))  # weekly retro
        self.assertIsNone(self.parse(4))  # watercooler
        self.assertIsNone(self.parse(0, tag_list=['WaterCooler']))

    def test_other_entry_types_are_skipped(self):
        self.assertIsNone(self.parse(0, type_of='podcast_episode'))

    def test_an_article_missing_an_essential_field_is_skipped(self):
        for field in ('id', 'title', 'url', 'published_at'):
            with self.subTest(field=field):
                self.assertIsNone(self.parse(0, **{field: None}))
        self.assertIsNone(self.parse(0, title='   '))

    def test_bad_dates_are_skipped_and_naive_ones_are_read_as_utc(self):
        self.assertIsNone(self.parse(0, published_at='not a date'))
        self.assertIsNone(self.parse(0, published_at='2026-13-45T00:00:00Z'))
        item = self.parse(0, published_at='2026-11-30T08:33:45')
        self.assertEqual(item.published_at, datetime(2026, 11, 30, 8, 33, 45, tzinfo=timezone.utc))

    def test_links_must_be_http(self):
        for url in ('javascript:alert(1)', 'ftp://example.com/a', 'dev.to/a'):
            with self.subTest(url=url):
                self.assertIsNone(self.parse(0, url=url))

    def test_an_unusable_canonical_address_is_dropped_not_the_article(self):
        item = self.parse(0, canonical_url='javascript:alert(1)')
        self.assertEqual(item.canonical_url, '')
        self.assertEqual(item.dedupe_url, item.url)

    def test_images_must_be_http(self):
        self.assertEqual(self.parse(0, cover_image='javascript:alert(1)').image_url, '')
        self.assertEqual(self.parse(0, cover_image=None).image_url, '')

    def test_the_author_falls_back_to_the_username(self):
        self.assertEqual(self.parse(0, user={'username': 'ada'}).author, 'ada')
        self.assertEqual(self.parse(0, user=None).author, '')

    def test_tags_are_trimmed_and_lower_cased(self):
        self.assertEqual(self.parse(0, tag_list=['  Python ', '', 'Web']).tags, ('python', 'web'))

    def test_tags_fall_back_to_the_comma_separated_string(self):
        item = self.parse(0, tag_list=None, tags='python, web ,')
        self.assertEqual(item.tags, ('python', 'web'))


class DevToFetchTests(SimpleTestCase):
    def setUp(self):
        self.provider = DevToProvider()
        self.records = load('devto_articles.json')

    def fetch_with(self, **kwargs):
        with mock.patch('news.providers.devto.get_json', **kwargs) as get_json:
            return self.provider.fetch(), get_json

    def test_fetch_returns_the_publishable_articles_in_order(self):
        items, get_json = self.fetch_with(return_value=self.records)
        self.assertEqual([item.external_id for item in items], ['5146876', '5153559', '5153695'])
        get_json.assert_called_once_with(
            devto.ARTICLES_URL,
            {'per_page': 30, 'top': 7},
            accept='application/vnd.forem.api-v1+json',
        )

    def test_entries_that_are_not_objects_are_ignored(self):
        items, _ = self.fetch_with(return_value=[self.records[0], 'oops', None, 7, self.records[2]])
        self.assertEqual([item.external_id for item in items], ['5146876', '5153559'])

    def test_a_reply_that_is_not_a_list_is_an_error(self):
        with self.assertRaises(ProviderError):
            self.fetch_with(return_value={'error': 'bad request', 'status': 400})

    def test_source_errors_are_passed_on(self):
        with self.assertRaises(ProviderError):
            self.fetch_with(side_effect=ProviderError('request failed (Timeout)'))
