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


class ClassifyRealTitleTests(SimpleTestCase):
    """Titles seen on the live sources on 3 Dec 2026 that the first keyword lists missed."""

    def test_titles_that_are_now_recognised(self):
        expected = {
            'NixOS 26.11': ['devops'],
            "Show HN: Nixorium – NixOS fleet management, in daily use in my school's labs": ['devops'],
            'Laravel for COBOL': ['web'],
            'How Far Behind Are Open-Weight Models?': ['ai'],
            'MiniMax-M4, an open-weight, natively multimodal Mixture-of-Experts (MoE) model': ['ai'],
            'Unmodified 748B DeepSeek-v4.1-Flash on one RTX 4090': ['ai'],
            'Post-quantum key exchange in Tailscale v1.106': ['security'],
            'Cloudflare will be fully post-quantum in 2027': ['security'],
            'Critical 21-year-old Linux flaw lets hackers bypass firewall rules': ['security'],
        }
        for title, topics in expected.items():
            with self.subTest(title=title):
                self.assertEqual(classify([], title), topics)

    def test_tags_that_are_now_recognised(self):
        self.assertEqual(classify(['nix'], ''), ['devops'])
        self.assertEqual(classify(['nixos'], ''), ['devops'])
        self.assertEqual(classify(['laravel'], ''), ['web'])

    def test_titles_that_are_deliberately_left_without_a_topic(self):
        # A bare "model" says nothing about AI, and "Mistral" here is a crash simulator, not the AI company.
        for title in ('Prelude 9B open European model', 'Mistral Crash Dynamics, aka Crashtral'):
            with self.subTest(title=title):
                self.assertEqual(classify([], title), [])

    def test_language_and_network_tags_are_not_one_of_our_topics(self):
        for tag in ('rust', 'haskell', 'compilers', 'assembly', 'networking', 'linux'):
            with self.subTest(tag=tag):
                self.assertEqual(classify([tag], ''), [])
