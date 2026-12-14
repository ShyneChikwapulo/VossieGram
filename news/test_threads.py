from types import SimpleNamespace

from django.test import SimpleTestCase

from news.models import Comment
from news.threads import build_threads


def c(pk, parent=None, state=Comment.VISIBLE, body=None):
    return SimpleNamespace(pk=pk, parent_id=parent, state=state, body=body or f'text {pk}')


class BuildThreadsTests(SimpleTestCase):
    def shape(self, comments):
        threads, count = build_threads(comments)
        return [(t.comment.pk, [r.pk for r in t.replies], t.removed_label) for t in threads], count

    def test_no_comments_gives_nothing(self):
        self.assertEqual(self.shape([]), ([], 0))

    def test_a_visible_comment_is_a_thread_of_its_own(self):
        self.assertEqual(self.shape([c(1)]), ([(1, [], None)], 1))

    def test_replies_are_grouped_under_their_comment_in_the_order_given(self):
        comments = [c(1), c(2), c(3, parent=1), c(4, parent=2), c(5, parent=1)]
        self.assertEqual(self.shape(comments), ([(1, [3, 5], None), (2, [4], None)], 5))

    def test_a_removed_comment_without_visible_replies_disappears(self):
        for state in (Comment.DELETED, Comment.HIDDEN):
            with self.subTest(state=state):
                self.assertEqual(self.shape([c(1), c(2, state=state)]), ([(1, [], None)], 1))
                self.assertEqual(
                    self.shape([c(1, state=state), c(2, parent=1, state=Comment.HIDDEN)]), ([], 0),
                )

    def test_a_removed_comment_with_visible_replies_becomes_a_placeholder(self):
        deleted = self.shape([c(1, state=Comment.DELETED), c(2, parent=1)])
        self.assertEqual(deleted, ([(1, [2], '[deleted]')], 1))
        hidden = self.shape([c(1, state=Comment.HIDDEN), c(2, parent=1)])
        self.assertEqual(hidden, ([(1, [2], '[removed by a moderator]')], 1))

    def test_the_text_of_a_removed_comment_is_never_available(self):
        threads, _ = build_threads([c(1, state=Comment.DELETED, body='secret'), c(2, parent=1)])
        self.assertIsNone(threads[0].text)
        shown, _ = build_threads([c(3, body='open')])
        self.assertEqual(shown[0].text, 'open')

    def test_removed_replies_are_left_out_and_not_counted(self):
        comments = [c(1), c(2, parent=1), c(3, parent=1, state=Comment.DELETED), c(4, parent=1, state=Comment.HIDDEN)]
        self.assertEqual(self.shape(comments), ([(1, [2], None)], 2))

    def test_replies_to_comments_that_are_not_there_are_ignored(self):
        self.assertEqual(self.shape([c(1), c(7, parent=99)]), ([(1, [], None)], 1))
