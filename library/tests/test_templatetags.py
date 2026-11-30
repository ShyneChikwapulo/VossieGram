from django.test import SimpleTestCase

from library.templatetags.library_ui import safe_url, source_label


class SafeUrlTests(SimpleTestCase):
    def test_absolute_http_and_https_urls_pass_through(self):
        for url in ('https://example.org/book.pdf', 'http://example.org/b?x=1&y=2'):
            with self.subTest(url=url):
                self.assertEqual(safe_url(url), url)

    def test_everything_else_is_dropped(self):
        for url in (
            'javascript:alert(1)', 'JaVaScRiPt:alert(1)', 'data:text/html,<script>', 'ftp://example.org/x',
            '//evil.example/x', '/relative/path', 'https://', 'http://[bad', '', None,
        ):
            with self.subTest(url=url):
                self.assertEqual(safe_url(url), '')


class SourceLabelTests(SimpleTestCase):
    def test_known_sources_get_their_display_name(self):
        self.assertEqual(source_label('openstax'), 'OpenStax')
        self.assertEqual(source_label('internetarchive'), 'Internet Archive')
        self.assertEqual(source_label('gutendex'), 'Project Gutenberg')
        self.assertEqual(source_label('openlibrary'), 'Open Library')

    def test_unknown_sources_fall_back_to_their_name(self):
        self.assertEqual(source_label('mystery'), 'mystery')
