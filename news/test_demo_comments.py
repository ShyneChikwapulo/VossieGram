from django.test import SimpleTestCase

from news.demo import DEMO_ARTICLES, DEMO_COMMENTS
from news.models import Comment

ARTICLE_HOURS = {article[0]: article[5] for article in DEMO_ARTICLES}
USERNAMES = {'ada', 'kofi', 'thandi', 'miguel'}
BY_KEY = {comment[0]: comment for comment in DEMO_COMMENTS}
KEY, ARTICLE, AUTHOR, REPLY_TO, BODY, STATE, HOURS_AGO = range(7)


class DemoCommentDataTests(SimpleTestCase):
    def test_keys_are_unique(self):
        self.assertEqual(len(BY_KEY), len(DEMO_COMMENTS))

    def test_each_comment_is_on_a_real_article_by_a_demo_user(self):
        for comment in DEMO_COMMENTS:
            with self.subTest(key=comment[KEY]):
                self.assertIn(comment[ARTICLE], ARTICLE_HOURS)
                self.assertIn(comment[AUTHOR], USERNAMES)

    def test_states_are_valid(self):
        valid = {state for state, _ in Comment.STATES}
        for comment in DEMO_COMMENTS:
            with self.subTest(key=comment[KEY]):
                self.assertIn(comment[STATE], valid)

    def test_bodies_are_present_and_fit_the_limit(self):
        for comment in DEMO_COMMENTS:
            with self.subTest(key=comment[KEY]):
                self.assertEqual(comment[BODY], comment[BODY].strip())
                self.assertTrue(0 < len(comment[BODY]) <= Comment.MAX_LENGTH)

    def test_replies_follow_the_rules_for_replies(self):
        keys = [comment[KEY] for comment in DEMO_COMMENTS]
        for comment in DEMO_COMMENTS:
            if comment[REPLY_TO] is None:
                continue
            with self.subTest(key=comment[KEY]):
                parent = BY_KEY[comment[REPLY_TO]]
                self.assertLess(keys.index(parent[KEY]), keys.index(comment[KEY]))  # the parent comes first
                self.assertEqual(parent[ARTICLE], comment[ARTICLE])
                self.assertIsNone(parent[REPLY_TO])  # replies go one level deep

    def test_comments_come_after_their_article_and_replies_after_their_parent(self):
        for comment in DEMO_COMMENTS:
            with self.subTest(key=comment[KEY]):
                self.assertLess(comment[HOURS_AGO], ARTICLE_HOURS[comment[ARTICLE]])
                if comment[REPLY_TO]:
                    self.assertLess(comment[HOURS_AGO], BY_KEY[comment[REPLY_TO]][HOURS_AGO])

    def test_the_demo_shows_every_kind_of_thread(self):
        replied_to = {comment[REPLY_TO] for comment in DEMO_COMMENTS if comment[REPLY_TO]}
        deleted_with_reply = [c for c in DEMO_COMMENTS if c[STATE] == Comment.DELETED and c[KEY] in replied_to]
        hidden_without_reply = [c for c in DEMO_COMMENTS if c[STATE] == Comment.HIDDEN and c[KEY] not in replied_to]
        self.assertTrue(replied_to)
        self.assertTrue(deleted_with_reply)
        self.assertTrue(hidden_without_reply)
