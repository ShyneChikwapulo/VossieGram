from library.providers.gutendex import GutendexProvider
from library.service import get_book, search_books
from library.tests.test_service import FakeProvider, ServiceTestCase, make_book, make_providers


class DetailPrimingTests(ServiceTestCase):
    def test_complete_search_results_make_the_detail_lookup_unnecessary(self):
        book = make_book('gutendex', '1513', title='Romeo and Juliet')
        gutendex = FakeProvider('gutendex', [book])
        gutendex.search_results_are_complete = True
        providers = make_providers(gutendex=gutendex)

        search_books('romeo', providers=providers)

        self.assertEqual(get_book('gutendex', '1513', providers=providers), book)
        self.assertNotIn(('detail', '1513'), gutendex.calls)

    def test_incomplete_search_results_still_need_a_detail_lookup(self):
        book = make_book('openstax', 'algebra-1')
        openstax = FakeProvider('openstax', [book], detail=book)
        providers = make_providers(openstax=openstax)

        search_books('algebra', providers=providers)
        get_book('openstax', 'algebra-1', providers=providers)

        self.assertIn(('detail', 'algebra-1'), openstax.calls)

    def test_only_the_gutenberg_adapter_declares_complete_results(self):
        self.assertTrue(GutendexProvider.search_results_are_complete)
