from django.test import SimpleTestCase

from news.links import canonical_url
from news.models import hash_url


class CanonicalUrlTests(SimpleTestCase):
    def check(self, url, expected):
        with self.subTest(url=url):
            self.assertEqual(canonical_url(url), expected)

    def test_scheme_and_host_are_lowercased_but_the_path_is_not(self):
        self.check('HTTP://Example.COM/Path/To', 'https://example.com/Path/To')

    def test_http_and_https_are_the_same_link(self):
        self.check('http://example.com/a', 'https://example.com/a')
        self.check('https://example.com/a', 'https://example.com/a')

    def test_a_leading_www_is_dropped(self):
        self.check('https://www.example.com/a', 'https://example.com/a')

    def test_the_fragment_is_dropped(self):
        self.check('https://example.com/a#section-2', 'https://example.com/a')

    def test_tracking_parameters_are_dropped_and_others_kept(self):
        self.check(
            'https://example.com/a?utm_source=x&id=5&fbclid=abc&utm_medium=y&gclid=z',
            'https://example.com/a?id=5',
        )
        self.check('https://example.com/a?utm_source=x', 'https://example.com/a')

    def test_remaining_parameters_are_sorted(self):
        self.check('https://example.com/a?b=2&a=1', 'https://example.com/a?a=1&b=2')

    def test_repeated_and_blank_parameters_survive(self):
        self.check('https://example.com/a?a=1&a=2', 'https://example.com/a?a=1&a=2')
        self.check('https://example.com/a?q=', 'https://example.com/a?q=')

    def test_a_trailing_slash_is_dropped_except_on_the_root(self):
        self.check('https://example.com/a/', 'https://example.com/a')
        self.check('https://example.com', 'https://example.com/')
        self.check('https://example.com/', 'https://example.com/')

    def test_default_ports_are_dropped_and_others_kept(self):
        self.check('https://example.com:443/a', 'https://example.com/a')
        self.check('http://example.com:80/a', 'https://example.com/a')
        self.check('https://example.com:8080/a', 'https://example.com:8080/a')

    def test_credentials_are_dropped(self):
        self.check('https://user:secret@example.com/a', 'https://example.com/a')

    def test_surrounding_whitespace_is_ignored(self):
        self.check('  https://example.com/a  ', 'https://example.com/a')

    def test_other_schemes_are_rejected(self):
        for url in ('ftp://example.com/a', 'javascript:alert(1)', 'mailto:a@example.com', 'data:text/html,hi'):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    canonical_url(url)

    def test_urls_without_a_host_are_rejected(self):
        for url in ('', '   ', '/relative/path', 'https:///path', 'example.com/a'):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    canonical_url(url)

    def test_the_same_story_from_two_sources_gets_the_same_hash(self):
        first = canonical_url('https://www.example.com/post/?utm_source=hn#comments')
        second = canonical_url('http://example.com/post')
        self.assertEqual(hash_url(first), hash_url(second))
