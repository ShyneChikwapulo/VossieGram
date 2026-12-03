from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from news import sources
from news.classify import classify
from news.providers import freecodecamp
from news.providers.base import ProviderError
from news.providers.freecodecamp import FreeCodeCampProvider

FIXTURES = Path(__file__).parent / 'tests' / 'fixtures'

HEADER = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<rss version="2.0" xmlns:dc="http://purl.org/dc/elements/1.1/" '
    'xmlns:media="http://search.yahoo.com/mrss/"><channel><title>Feed</title>'
)
FOOTER = '</channel></rss>'


def feed(*entries):
    return (HEADER + ''.join(entries) + FOOTER).encode()


def entry(title='A title', link='https://example.com/a', guid='abc123',
          published='Wed, 02 Dec 2026 18:08:06 +0000', description='Short', creator='Ada',
          categories=('python',), image='https://example.com/i.png'):
    parts = []
    if title is not None:
        parts.append(f'<title>{title}</title>')
    if link is not None:
        parts.append(f'<link>{link}</link>')
    if guid is not None:
        parts.append(f'<guid isPermaLink="false">{guid}</guid>')
    if published is not None:
        parts.append(f'<pubDate>{published}</pubDate>')
    if description is not None:
        parts.append(f'<description>{description}</description>')
    if creator is not None:
        parts.append(f'<dc:creator>{creator}</dc:creator>')
    parts += [f'<category>{category}</category>' for category in categories]
    if image is not None:
        parts.append(f'<media:content url="{image}" medium="image"/>')
    return '<item>' + ''.join(parts) + '</item>'


class FreeCodeCampRealFeedTests(SimpleTestCase):
    def setUp(self):
        self.provider = FreeCodeCampProvider()
        self.items = self.provider.parse_feed((FIXTURES / 'freecodecamp_rss.xml').read_bytes())

    def test_it_identifies_itself(self):
        self.assertEqual(self.provider.name, 'freecodecamp')
        self.assertEqual(sources.label(self.provider.name), 'freeCodeCamp')
        self.assertFalse(self.provider.requires_topic)

    def test_every_article_is_read_in_feed_order(self):
        self.assertEqual(
            [item.external_id for item in self.items],
            [
                '6b105e86d822001f7d611b1a', '6b1049f4ae28eaa526daa1aa', '6b0efd53f95e25e6b6366733',
                '6b0ef9214de318dc98dd0ba7', '6b0eec38d8ddb3a3496c77d9', '6b0e018d2cb66b3df319a012',
            ],
        )

    def test_an_article_is_mapped(self):
        item = self.items[0]
        self.assertEqual(item.source, 'freecodecamp')
        self.assertEqual(item.title, 'The Math Behind Using LoRA to Fine-Tune LLMs')
        self.assertEqual(
            item.url,
            'https://www.freecodecamp.org/news/the-math-behind-using-lora-to-fine-tune-llms/',
        )
        self.assertEqual(item.canonical_url, '')
        self.assertEqual(item.published_at, datetime(2026, 12, 2, 18, 8, 6, tzinfo=timezone.utc))
        self.assertEqual(item.author, 'Dev J. Shah')
        self.assertEqual(
            item.image_url,
            'https://cdn.hashnode.com/uploads/covers/5e1e335a7a1d3fcc59028c64/6eb87488-ad56-4063-a57d-c5c19e4d9dcf.png',
        )
        self.assertEqual(item.tags, ('llm', 'finetuning', 'lora-math', 'mathjax'))

    def test_padded_text_is_tidied(self):
        for item in self.items:
            with self.subTest(title=item.title):
                self.assertEqual(item.title, item.title.strip())
                self.assertEqual(item.summary, item.summary.strip())
                self.assertNotIn('  ', item.summary)
        self.assertTrue(self.items[0].summary.startswith("If you've been following the world of Large Language Models"))

    def test_tags_keep_their_spelling_apart_from_case(self):
        self.assertEqual(
            self.items[2].tags,
            ('social engineering', 'cybersecurity', 'developer security', '#phishingattacks',
             'online scams', 'onlinescamsprevention'),
        )

    def test_the_real_articles_get_sensible_topics(self):
        topics = [classify(item.tags, item.title) for item in self.items]
        self.assertEqual(
            topics,
            [['ai'], ['python', 'databases'], ['security'], [], ['security'], ['python', 'security']],
        )


class FreeCodeCampParseTests(SimpleTestCase):
    def setUp(self):
        self.provider = FreeCodeCampProvider()

    def parse(self, *entries):
        return self.provider.parse_feed(feed(*entries))

    def test_an_article_missing_an_essential_field_is_skipped(self):
        for field in ('title', 'link', 'published'):
            with self.subTest(field=field):
                self.assertEqual(self.parse(entry(**{field: None})), [])
        self.assertEqual(self.parse(entry(title='   ')), [])

    def test_without_a_guid_the_link_identifies_the_article(self):
        (item,) = self.parse(entry(guid=None))
        self.assertEqual(item.external_id, 'https://example.com/a')

    def test_dates_with_an_offset_or_no_zone_are_read_as_utc_moments(self):
        (offset,) = self.parse(entry(published='Wed, 02 Dec 2026 18:08:06 +0200'))
        self.assertEqual(offset.published_at, datetime(2026, 12, 2, 16, 8, 6, tzinfo=timezone.utc))
        (unzoned,) = self.parse(entry(published='Wed, 02 Dec 2026 18:08:06 -0000'))
        self.assertEqual(unzoned.published_at, datetime(2026, 12, 2, 18, 8, 6, tzinfo=timezone.utc))

    def test_unreadable_dates_are_skipped(self):
        for value in ('not a date', '2026-12-02', 'Wed, 99 Dec 2026 18:08:06 +0000'):
            with self.subTest(value=value):
                self.assertEqual(self.parse(entry(published=value)), [])

    def test_links_must_be_http(self):
        for link in ('javascript:alert(1)', 'ftp://example.com/a', 'example.com/a'):
            with self.subTest(link=link):
                self.assertEqual(self.parse(entry(link=link)), [])

    def test_images_must_be_http_and_are_optional(self):
        self.assertEqual(self.parse(entry(image='javascript:alert(1)'))[0].image_url, '')
        self.assertEqual(self.parse(entry(image=None))[0].image_url, '')

    def test_markup_in_descriptions_is_removed(self):
        (item,) = self.parse(entry(description='&lt;p&gt;Hello &amp;amp; welcome&lt;/p&gt;'))
        self.assertEqual(item.summary, 'Hello & welcome')

    def test_long_descriptions_are_cut(self):
        (item,) = self.parse(entry(description='word ' * 200))
        self.assertLessEqual(len(item.summary), 300)
        self.assertTrue(item.summary.endswith('…'))

    def test_tags_are_trimmed_and_blank_ones_ignored(self):
        (item,) = self.parse(entry(categories=(' Python ', '  ', 'WEB')))
        self.assertEqual(item.tags, ('python', 'web'))

    def test_a_missing_author_is_empty(self):
        self.assertEqual(self.parse(entry(creator=None))[0].author, '')

    def test_an_empty_channel_gives_no_articles(self):
        self.assertEqual(self.parse(), [])


class FreeCodeCampSafetyTests(SimpleTestCase):
    def setUp(self):
        self.provider = FreeCodeCampProvider()

    def test_documents_that_are_not_an_rss_feed_are_errors(self):
        for body in (b'<html><body>Maintenance</body></html>', b'<rss version="2.0"></rss>', b'not xml at all', b''):
            with self.subTest(body=body[:30]):
                with self.assertRaises(ProviderError):
                    self.provider.parse_feed(body)

    def test_an_entity_expansion_bomb_is_refused(self):
        bomb = (
            b'<?xml version="1.0"?><!DOCTYPE rss [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;&a;">]>'
            b'<rss version="2.0"><channel><title>&b;</title></channel></rss>'
        )
        with self.assertRaises(ProviderError):
            self.provider.parse_feed(bomb)

    def test_external_entities_are_refused(self):
        xxe = (
            b'<?xml version="1.0"?><!DOCTYPE rss [<!ENTITY e SYSTEM "file:///etc/passwd">]>'
            b'<rss version="2.0"><channel><title>&e;</title></channel></rss>'
        )
        with self.assertRaises(ProviderError):
            self.provider.parse_feed(xxe)


class FreeCodeCampFetchTests(SimpleTestCase):
    def setUp(self):
        self.provider = FreeCodeCampProvider()
        self.xml = (FIXTURES / 'freecodecamp_rss.xml').read_bytes()

    def test_fetch_reads_the_site_feed(self):
        with mock.patch('news.providers.freecodecamp.get_content', return_value=self.xml) as get_content:
            items = self.provider.fetch()
        self.assertEqual(len(items), 6)
        get_content.assert_called_once_with(freecodecamp.FEED_URL, accept=freecodecamp.FEED_ACCEPT)
        self.assertEqual(freecodecamp.FEED_URL, 'https://www.freecodecamp.org/news/rss/')

    def test_source_errors_are_passed_on(self):
        with mock.patch('news.providers.freecodecamp.get_content', side_effect=ProviderError('request failed (Timeout)')):
            with self.assertRaises(ProviderError):
                self.provider.fetch()
