from unittest import mock

from django.test import SimpleTestCase

from library.books import ACCESS_OPEN
from library.providers.base import ProviderError
from library.providers.gutendex import GutendexProvider
from library.tests.helpers import load_fixture

GET_JSON = 'library.providers.gutendex.get_json'


class GutendexSearchTests(SimpleTestCase):
    def run_search(self, query='algebra', **kwargs):
        with mock.patch(GET_JSON, return_value=load_fixture('gutendex_search')) as fake:
            page = GutendexProvider().search(query, **kwargs)
        return page, fake

    def test_audio_only_entries_are_dropped(self):
        page, _ = self.run_search()
        titles = [book.title for book in page.books]
        self.assertNotIn('Philosophy and Fun of Algebra', titles)
        self.assertEqual(len(page.books), 4)
        self.assertEqual(page.total, 12)

    def test_maps_a_real_entry_with_read_and_download_links(self):
        book = self.run_search()[0].books[0]
        self.assertEqual(book.id, 'gutendex:38536')
        self.assertEqual(book.title, 'A Review of Algebra')
        self.assertEqual(book.authors, ('Romeyn Henry Rivenburg',))
        self.assertEqual(
            book.cover_url, 'https://www.gutenberg.org/cache/epub/38536/pg38536.cover.medium.jpg'
        )
        self.assertEqual(book.languages, ('en',))
        self.assertEqual(book.license, 'Public domain (US)')
        self.assertEqual(book.access, ACCESS_OPEN)
        self.assertEqual(book.info_url, 'https://www.gutenberg.org/ebooks/38536')
        self.assertEqual(book.read_url, 'https://www.gutenberg.org/ebooks/38536.html.images')
        self.assertIn('high school students', book.description)
        self.assertEqual([d.label for d in book.downloads], ['EPUB', 'Kindle (MOBI)', 'Plain text'])
        plain = next(d for d in book.downloads if d.label == 'Plain text')
        self.assertEqual(plain.url, 'https://www.gutenberg.org/ebooks/38536.txt.utf-8')

    def test_entries_without_html_have_downloads_but_no_read_link(self):
        book = next(b for b in self.run_search()[0].books if b.external_id == '13309')
        self.assertEqual(book.read_url, '')
        self.assertEqual([d.label for d in book.downloads], ['PDF'])
        self.assertEqual(book.authors, ('Wallace C. Boyden',))

    def test_language_is_carried_over(self):
        book = next(b for b in self.run_search()[0].books if b.external_id == '20313')
        self.assertEqual(book.languages, ('de',))

    def test_search_passes_the_query_and_page(self):
        _, fake = self.run_search(page=3)
        self.assertEqual(fake.call_args.args[0], 'https://gutendex.com/books')
        self.assertEqual(fake.call_args.args[1], {'page': 3, 'search': 'algebra'})

    def test_blank_query_browses_the_most_popular_books(self):
        _, fake = self.run_search(query='  ')
        self.assertEqual(fake.call_args.args[1], {'page': 1})

    def test_source_failures_propagate(self):
        with mock.patch(GET_JSON, side_effect=ProviderError('down')):
            with self.assertRaises(ProviderError):
                GutendexProvider().search('x')


class GutendexParseTests(SimpleTestCase):
    def parse(self, **item):
        base = {
            'id': 1, 'title': 'T', 'authors': [], 'subjects': [], 'languages': [],
            'formats': {}, 'media_type': 'Text', 'copyright': False,
        }
        return GutendexProvider().parse({**base, **item})

    def test_author_names_are_flipped_and_parentheticals_removed(self):
        book = self.parse(authors=[
            {'name': 'Boole, Mary Everest'},
            {'name': 'Plato'},
            {'name': 'Boyden, Wallace C. (Wallace Clarke)'},
        ])
        self.assertEqual(book.authors, ('Mary Everest Boole', 'Plato', 'Wallace C. Boyden'))

    def test_textbook_subjects_are_flagged(self):
        self.assertTrue(self.parse(subjects=['Algebra -- Textbooks']).is_textbook)
        self.assertFalse(self.parse(subjects=['Algebra']).is_textbook)

    def test_a_book_without_a_cover_has_no_cover_url(self):
        self.assertEqual(self.parse().cover_url, '')

    def test_copyrighted_entries_carry_no_licence_claim(self):
        self.assertEqual(self.parse(copyright=True).license, '')

    def test_entries_without_a_title_or_text_content_are_skipped(self):
        provider = GutendexProvider()
        self.assertIsNone(provider.parse({'id': 1, 'media_type': 'Text'}))
        self.assertIsNone(provider.parse({'id': 1, 'title': 'T', 'media_type': 'Sound'}))
