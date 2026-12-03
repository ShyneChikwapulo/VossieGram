import json
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from news import sources
from news.providers import hackernews
from news.providers.base import ProviderError
from news.providers.hackernews import HackerNewsProvider

FIXTURES = Path(__file__).parent / 'tests' / 'fixtures'


def load(name):
    return json.loads((FIXTURES / name).read_text())


class HackerNewsParseTests(SimpleTestCase):
    def setUp(self):
        self.provider = HackerNewsProvider()
        self.records = load('hackernews_items.json')

    def parse(self, index=0, **changes):
        return self.provider.parse({**self.records[index], **changes})

    def test_it_identifies_itself(self):
        self.assertEqual(self.provider.name, 'hackernews')
        self.assertEqual(sources.label(self.provider.name), 'Hacker News')

    def test_it_asks_for_a_topic_because_the_front_page_is_not_all_software(self):
        self.assertTrue(self.provider.requires_topic)

    def test_a_real_story_is_mapped(self):
        item = self.parse(0)
        self.assertEqual(item.source, 'hackernews')
        self.assertEqual(item.external_id, '50742477')
        self.assertEqual(item.title, 'Anatomy of an AI Kill Chain')
        self.assertEqual(item.url, 'https://ai-killchain.airwars.org')
        self.assertEqual(item.published_at, datetime.fromtimestamp(1796285918, tz=timezone.utc))

    def test_nothing_is_invented_that_the_source_does_not_give(self):
        item = self.parse(0)
        # The submitter is not the author, and Hacker News has no summaries, images or tags.
        self.assertEqual((item.author, item.summary, item.image_url, item.canonical_url), ('', '', '', ''))
        self.assertEqual(item.tags, ())

    def test_show_hn_stories_are_kept_with_their_titles(self):
        item = self.parse(3)
        self.assertTrue(item.title.startswith('Show HN:'))
        self.assertTrue(item.url.startswith('https://github.com/'))

    def test_ask_hn_posts_without_a_link_are_skipped(self):
        self.assertIsNone(self.parse(8))

    def test_job_posts_are_skipped(self):
        self.assertIsNone(self.parse(9))

    def test_other_item_types_are_skipped(self):
        for kind in ('comment', 'poll', 'pollopt'):
            with self.subTest(kind=kind):
                self.assertIsNone(self.parse(0, type=kind))

    def test_dead_and_deleted_items_are_skipped(self):
        self.assertIsNone(self.parse(0, dead=True))
        self.assertIsNone(self.parse(0, deleted=True))

    def test_a_story_missing_an_essential_field_is_skipped(self):
        for field in ('id', 'title', 'url', 'time'):
            with self.subTest(field=field):
                self.assertIsNone(self.parse(0, **{field: None}))
        self.assertIsNone(self.parse(0, title='   '))

    def test_unreadable_times_are_skipped(self):
        for value in ('yesterday', None, True, 10 ** 20, float('nan'), float('inf')):
            with self.subTest(value=value):
                self.assertIsNone(self.parse(0, time=value))

    def test_links_must_be_http(self):
        for url in ('javascript:alert(1)', 'ftp://example.com/a', 'example.com/a'):
            with self.subTest(url=url):
                self.assertIsNone(self.parse(0, url=url))

    def test_titles_collapse_whitespace_but_keep_angle_brackets(self):
        # Titles are plain text, so markup-like words in them are part of the title.
        item = self.parse(0, title='  Why <div> matters \n  today ')
        self.assertEqual(item.title, 'Why <div> matters today')


class HackerNewsFetchTests(SimpleTestCase):
    def setUp(self):
        self.provider = HackerNewsProvider()
        self.ranking = load('hackernews_topstories.json')
        self.by_id = {record['id']: record for record in load('hackernews_items.json')}

    def lookup(self, url, *args, **kwargs):
        if url == hackernews.TOPSTORIES_URL:
            return self.ranking
        item_id = int(url.rsplit('/', 1)[1].removesuffix('.json'))
        return self.by_id.get(item_id)  # an item that is not available comes back as null

    def fetch(self, side_effect=None):
        with mock.patch('news.providers.hackernews.get_json', side_effect=side_effect or self.lookup) as get_json:
            return self.provider.fetch(), get_json

    def ids(self, items):
        return [item.external_id for item in items]

    def test_fetch_returns_the_stories_in_ranking_order(self):
        items, _ = self.fetch()
        self.assertEqual(
            self.ids(items),
            ['50742477', '50730738', '50736464', '50742379', '50734452', '50743564', '50740535', '50705804'],
        )

    def test_it_requests_the_ranking_then_each_story(self):
        _, get_json = self.fetch()
        requested = [call.args[0] for call in get_json.call_args_list]
        self.assertEqual(requested[0], 'https://hacker-news.firebaseio.com/v0/topstories.json')
        self.assertEqual(
            set(requested[1:]),
            {hackernews.ITEM_URL.format(id=item_id) for item_id in self.ranking},
        )
        self.assertIn('https://hacker-news.firebaseio.com/v0/item/50742477.json', requested)
        self.assertEqual(len(requested), 1 + len(self.ranking))

    def test_it_looks_up_only_the_top_stories(self):
        with mock.patch.object(hackernews, 'STORY_LIMIT', 3):
            items, get_json = self.fetch()
        self.assertEqual(self.ids(items), ['50742477', '50730738', '50736464'])
        self.assertEqual(get_json.call_count, 4)

    def test_ranking_entries_that_are_not_ids_are_ignored(self):
        self.ranking = ['x', None, True, 1.5, 50742477]
        items, get_json = self.fetch()
        self.assertEqual(self.ids(items), ['50742477'])
        self.assertEqual(get_json.call_count, 2)

    def test_a_story_record_that_is_not_an_object_is_ignored(self):
        self.by_id[50730738] = 'oops'
        items, _ = self.fetch()
        self.assertNotIn('50730738', self.ids(items))
        self.assertEqual(len(items), 7)

    def test_one_failed_lookup_does_not_lose_the_rest(self):
        def flaky(url, *args, **kwargs):
            if url.endswith('/50730738.json'):
                raise ProviderError('request failed (Timeout)')
            return self.lookup(url)

        items, _ = self.fetch(flaky)
        self.assertNotIn('50730738', self.ids(items))
        self.assertEqual(len(items), 7)

    def test_every_lookup_failing_is_an_error_not_an_empty_feed(self):
        def broken(url, *args, **kwargs):
            if url == hackernews.TOPSTORIES_URL:
                return self.ranking
            raise ProviderError('request failed (Timeout)')

        with self.assertRaises(ProviderError):
            self.fetch(broken)

    def test_an_empty_ranking_gives_no_items_and_no_error(self):
        self.ranking = []
        items, get_json = self.fetch()
        self.assertEqual(items, [])
        self.assertEqual(get_json.call_count, 1)

    def test_a_ranking_that_is_not_a_list_is_an_error(self):
        self.ranking = {'error': 'unavailable'}
        with self.assertRaises(ProviderError):
            self.fetch()

    def test_failure_to_get_the_ranking_is_passed_on(self):
        with self.assertRaises(ProviderError):
            self.fetch(mock.Mock(side_effect=ProviderError('request failed (Timeout)')))
