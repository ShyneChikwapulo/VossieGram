from django.test import SimpleTestCase

from news.text import plain_text, truncate


class PlainTextTests(SimpleTestCase):
    def test_tags_are_removed(self):
        self.assertEqual(plain_text('<p>Hello <b>world</b></p>'), 'Hello world')

    def test_entities_are_unescaped(self):
        self.assertEqual(plain_text('Fish &amp; chips &quot;to go&quot;'), 'Fish & chips "to go"')

    def test_runs_of_whitespace_collapse_to_one_space(self):
        self.assertEqual(plain_text('  a \n\t b    c  '), 'a b c')

    def test_missing_values_give_an_empty_string(self):
        self.assertEqual(plain_text(None), '')
        self.assertEqual(plain_text(''), '')


class TruncateTests(SimpleTestCase):
    def test_short_text_is_unchanged(self):
        self.assertEqual(truncate('hello', 10), 'hello')
        self.assertEqual(truncate('hello', 5), 'hello')

    def test_long_text_is_cut_to_the_limit_with_an_ellipsis(self):
        result = truncate('abcdefghij', 5)
        self.assertEqual(result, 'abcd…')
        self.assertEqual(len(result), 5)

    def test_trailing_space_before_the_cut_is_removed(self):
        self.assertEqual(truncate('ab cd ef', 4), 'ab…')
