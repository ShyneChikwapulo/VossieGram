from django.test import SimpleTestCase

from news.classify import classify


class ClassifyTagsTests(SimpleTestCase):
    def test_known_tags_map_to_topics(self):
        self.assertEqual(classify(['python'], ''), ['python'])
        self.assertEqual(classify(['Django'], ''), ['python'])
        self.assertEqual(classify(['#JavaScript'], ''), ['web'])

    def test_tags_ignore_case_hashes_spaces_dashes_and_underscores(self):
        for tag in ('machine-learning', 'Machine Learning', 'machine_learning', '#MachineLearning'):
            with self.subTest(tag=tag):
                self.assertEqual(classify([tag], ''), ['ai'])

    def test_several_tags_for_one_topic_give_it_once(self):
        self.assertEqual(classify(['docker', 'kubernetes', 'devops'], ''), ['devops'])

    def test_topics_come_back_in_the_standard_order(self):
        self.assertEqual(classify(['security', 'python', 'web'], ''), ['web', 'python', 'security'])

    def test_unknown_tags_give_nothing(self):
        self.assertEqual(classify(['rust', 'cooking'], ''), [])

    def test_missing_input_gives_nothing(self):
        self.assertEqual(classify(None, None), [])
        self.assertEqual(classify([], ''), [])
        self.assertEqual(classify(['', None], ''), [])


class ClassifyTitleTests(SimpleTestCase):
    def test_keywords_in_the_title_map_to_topics(self):
        self.assertEqual(classify([], 'Postgres 17 is out'), ['databases'])
        self.assertEqual(classify([], 'Building a REST API with FastAPI'), ['python'])
        self.assertEqual(classify([], 'How I prepared for a coding interview'), ['career'])

    def test_titles_ignore_case(self):
        self.assertEqual(classify([], 'DOCKER in production'), ['devops'])

    def test_keywords_next_to_punctuation_still_match(self):
        self.assertEqual(classify([], 'Is AI eating the world?'), ['ai'])
        self.assertEqual(classify([], 'CI/CD pipelines, explained'), ['devops'])

    def test_keywords_inside_other_words_do_not_match(self):
        for title in ('Said hello', 'The painting', 'Sailing the fairway'):
            with self.subTest(title=title):
                self.assertEqual(classify([], title), [])

    def test_tags_and_title_are_combined(self):
        self.assertEqual(classify(['rust'], 'Rust and SQLite'), ['databases'])
        self.assertEqual(classify(['python'], 'Securing your Django app against CVE reports'), ['python', 'security'])
