from dataclasses import FrozenInstanceError
from datetime import datetime, timezone

from django.test import SimpleTestCase

from news.items import Item


def make_item(**overrides):
    values = {
        'source': 'devto',
        'external_id': '42',
        'title': 'A title',
        'url': 'https://example.com/a',
        'published_at': datetime(2026, 12, 1, tzinfo=timezone.utc),
        **overrides,
    }
    return Item(**values)


class ItemTests(SimpleTestCase):
    def test_the_id_combines_source_and_external_id(self):
        self.assertEqual(make_item().id, 'devto:42')

    def test_optional_fields_default_to_empty(self):
        item = make_item()
        self.assertEqual((item.canonical_url, item.summary, item.image_url, item.author), ('', '', '', ''))
        self.assertEqual(item.tags, ())

    def test_the_dedupe_url_prefers_the_canonical_address(self):
        self.assertEqual(make_item().dedupe_url, 'https://example.com/a')
        item = make_item(canonical_url='https://blog.example.org/original')
        self.assertEqual(item.dedupe_url, 'https://blog.example.org/original')

    def test_items_cannot_be_changed(self):
        with self.assertRaises(FrozenInstanceError):
            make_item().title = 'Another'
