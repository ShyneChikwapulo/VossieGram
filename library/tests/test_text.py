from django.test import SimpleTestCase

from library.providers.text import as_list, display_name, first, iso_languages, truncate


class TextHelperTests(SimpleTestCase):
    def test_as_list_accepts_missing_single_and_multiple_values(self):
        self.assertEqual(as_list(None), [])
        self.assertEqual(as_list(''), [])
        self.assertEqual(as_list('a'), ['a'])
        self.assertEqual(as_list(2012), ['2012'])
        self.assertEqual(as_list(['a', '', None, 'b']), ['a', 'b'])

    def test_first_returns_the_first_value_or_an_empty_string(self):
        self.assertEqual(first(['x', 'y']), 'x')
        self.assertEqual(first('x'), 'x')
        self.assertEqual(first(None), '')

    def test_iso_languages_maps_marc_codes_and_drops_unknown_ones(self):
        self.assertEqual(iso_languages('eng'), ('en',))
        self.assertEqual(iso_languages(['eng', 'zzz', 'afr']), ('en', 'af'))
        self.assertEqual(iso_languages(None), ())

    def test_display_name_flips_names_and_removes_parentheticals(self):
        self.assertEqual(display_name('Boole, Mary Everest'), 'Mary Everest Boole')
        self.assertEqual(display_name('Plato'), 'Plato')
        self.assertEqual(display_name('Boyden, Wallace C. (Wallace Clarke)'), 'Wallace C. Boyden')

    def test_truncate_shortens_with_an_ellipsis_only_when_needed(self):
        self.assertEqual(truncate('short', 10), 'short')
        shortened = truncate('word ' * 50, 20)
        self.assertLessEqual(len(shortened), 20)
        self.assertTrue(shortened.endswith('…'))
