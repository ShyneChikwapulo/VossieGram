from django.test import SimpleTestCase

from news.templatetags.news_ui import source_badge, source_cover

SOURCES = ['devto', 'hackernews', 'lobsters', 'freecodecamp']


class SourceToneTests(SimpleTestCase):
    def test_each_source_has_its_own_colours(self):
        self.assertEqual(len({source_badge(source) for source in SOURCES}), 4)
        self.assertEqual(len({source_cover(source) for source in SOURCES}), 4)

    def test_hacker_news_is_orange(self):
        self.assertIn('orange', source_badge('hackernews'))
        self.assertIn('orange', source_cover('hackernews'))

    def test_the_cover_is_a_gradient(self):
        for source in SOURCES:
            with self.subTest(source=source):
                self.assertIn('bg-linear-to-br', source_cover(source))

    def test_an_unknown_source_gets_a_default_that_is_not_one_of_the_known_ones(self):
        self.assertTrue(source_badge('mystery'))
        self.assertNotIn(source_badge('mystery'), {source_badge(source) for source in SOURCES})
        self.assertNotIn(source_cover('mystery'), {source_cover(source) for source in SOURCES})
