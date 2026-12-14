from datetime import timedelta
from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone

from main.tests import make_user
from news import commenting
from news.models import Comment
from news.test_comment_models import make_comment
from news.test_home import make_article


@override_settings(COMMENT_RATE_LIMIT=3, COMMENT_RATE_WINDOW=60)
class PostCommentTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.article = make_article()

    def post(self, body='Good point', parent=None, user=None, article=None):
        return commenting.post_comment(user or self.alice, article or self.article, body, parent)

    def refused(self, *args, **kwargs):
        with self.assertRaises(commenting.CommentError) as caught:
            self.post(*args, **kwargs)
        return str(caught.exception)

    def test_it_creates_a_visible_trimmed_top_level_comment(self):
        comment = self.post('  A thoughtful note \n')
        self.assertEqual(
            (comment.body, comment.author, comment.article, comment.parent, comment.state),
            ('A thoughtful note', self.alice, self.article, None, Comment.VISIBLE),
        )
        self.assertEqual(Comment.objects.get(), comment)

    def test_it_creates_a_reply_to_a_visible_top_level_comment(self):
        top = make_comment(self.article, self.bob, 'top')
        reply = self.post('a reply', parent=top.pk)
        self.assertEqual(reply.parent, top)
        self.assertEqual(self.post('another reply', parent=str(top.pk)).parent, top)  # as it arrives from a form

    def test_a_blank_parent_means_no_parent(self):
        for parent in (None, ''):
            with self.subTest(parent=parent):
                self.assertIsNone(self.post(f'comment {parent!r}', parent=parent).parent)

    def test_blank_and_overlong_comments_are_refused_with_a_reason(self):
        self.assertIn('Write something', self.refused('   '))
        self.assertIn('at most 1000', self.refused('x' * 1001))
        self.assertEqual(Comment.objects.count(), 0)

    def test_replies_are_only_allowed_to_a_visible_top_level_comment_on_the_same_article(self):
        top = make_comment(self.article, self.bob, 'top')
        reply = make_comment(self.article, self.bob, 'reply', parent=top)
        other = make_comment(make_article(), self.bob, 'on another article')
        deleted = make_comment(self.article, self.bob, 'gone', state=Comment.DELETED)
        hidden = make_comment(self.article, self.bob, 'hidden', state=Comment.HIDDEN)
        for label, parent in (
            ('a reply', reply.pk), ('another article', other.pk), ('deleted', deleted.pk),
            ('hidden', hidden.pk), ('unknown', 999999), ('junk', 'abc'),
        ):
            with self.subTest(parent=label):
                self.assertIn('reply', self.refused('nope', parent=parent))
        self.assertEqual(Comment.objects.count(), 5)  # only the ones made above

    def test_after_the_limit_further_comments_must_wait(self):
        with mock.patch('news.comment_throttle.now', return_value=1000.0):
            for number in range(3):
                self.post(f'comment {number}')
            with self.assertRaises(commenting.CommentRateLimited) as caught:
                self.post('one more')
        self.assertEqual(caught.exception.retry_after, 60)
        self.assertIsInstance(caught.exception, commenting.CommentError)
        self.assertIn('too quickly', str(caught.exception))
        self.assertEqual(Comment.objects.count(), 3)

    def test_the_limit_lifts_when_the_window_ends(self):
        with mock.patch('news.comment_throttle.now', return_value=1000.0):
            for number in range(3):
                self.post(f'comment {number}')
        with mock.patch('news.comment_throttle.now', return_value=1061.0):
            self.post('allowed again')
        self.assertEqual(Comment.objects.count(), 4)

    def test_refused_attempts_do_not_use_up_the_allowance(self):
        for _ in range(6):
            self.refused('   ')
        for number in range(3):
            self.post(f'comment {number}')
        self.assertEqual(Comment.objects.count(), 3)

    def test_each_person_has_their_own_allowance(self):
        with mock.patch('news.comment_throttle.now', return_value=1000.0):
            for number in range(3):
                self.post(f'comment {number}')
            self.post('bob can still post', user=self.bob)
        self.assertEqual(Comment.objects.filter(author=self.bob).count(), 1)

    def test_the_same_words_again_on_the_same_article_are_refused(self):
        self.post('Same words')
        self.assertIn('already posted', self.refused('  Same words '))
        self.assertEqual(Comment.objects.count(), 1)

    def test_the_same_words_are_fine_for_someone_else_or_on_another_article(self):
        self.post('Same words')
        self.post('Same words', user=self.bob)
        self.post('Same words', article=make_article())
        self.assertEqual(Comment.objects.count(), 3)

    def test_the_same_words_are_fine_again_after_the_window(self):
        self.post('Same words')
        Comment.objects.update(created_at=timezone.now() - timedelta(minutes=10))
        self.post('Same words')
        self.assertEqual(Comment.objects.count(), 2)

    def test_a_deleted_comment_still_counts_towards_the_duplicate_guard(self):
        self.post('Same words')
        Comment.objects.update(state=Comment.DELETED)
        self.assertIn('already posted', self.refused('Same words'))
