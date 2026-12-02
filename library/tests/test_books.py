import json

from django.test import SimpleTestCase

from library.books import ACCESS_INFO, ACCESS_OPEN, Book, Download


class BookTests(SimpleTestCase):
    def test_id_combines_provider_and_external_id(self):
        book = Book(provider='openlibrary', external_id='OL1W', title='T')
        self.assertEqual(book.id, 'openlibrary:OL1W')

    def test_defaults_describe_a_catalogue_only_entry(self):
        book = Book(provider='p', external_id='1', title='T')
        self.assertEqual(book.access, ACCESS_INFO)
        self.assertFalse(book.is_free)
        self.assertEqual(book.authors, ())

    def test_only_open_access_books_count_as_free(self):
        self.assertTrue(Book(provider='p', external_id='1', title='T', access=ACCESS_OPEN).is_free)

    def test_to_dict_is_json_serialisable_and_includes_derived_fields(self):
        book = Book(
            provider='p',
            external_id='1',
            title='T',
            authors=('A',),
            access=ACCESS_OPEN,
            downloads=(Download('EPUB', 'https://example.org/b.epub'),),
        )
        data = json.loads(json.dumps(book.to_dict()))
        self.assertEqual(data['id'], 'p:1')
        self.assertTrue(data['is_free'])
        self.assertEqual(data['authors'], ['A'])
        self.assertEqual(data['downloads'], [{'label': 'EPUB', 'url': 'https://example.org/b.epub'}])
