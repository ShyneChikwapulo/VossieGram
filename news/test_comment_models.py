from datetime import timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from main.tests import make_user
from news.models import Comment
from news.test_home import make_article


def make_comment(article, author, body='Nice read', **overrides):
    comment = Comment(article=article, author=author, body=body, **overrides)
    comment.full_clean()
    comment.save()
    return comment


class CommentModelTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.article = make_article()

    def test_a_new_comment_is_visible_and_top_level(self):
        comment = make_comment(self.article, self.alice)
        self.assertEqual((comment.state, comment.parent), (Comment.VISIBLE, None))
        self.assertIsNotNone(comment.created_at)

    def test_the_relations(self):
        comment = make_comment(self.article, self.alice)
        reply = make_comment(self.article, self.bob, parent=comment)
        self.assertEqual(list(self.article.comments.all()), [comment, reply])
        self.assertEqual(list(self.alice.article_comments.all()), [comment])
        self.assertEqual(list(comment.replies.all()), [reply])

    def test_comments_are_oldest_first(self):
        now = timezone.now()
        newer = make_comment(self.article, self.alice, created_at=now)
        older = make_comment(self.article, self.bob, created_at=now - timedelta(hours=1))
        self.assertEqual(list(Comment.objects.all()), [older, newer])

    def test_visible_leaves_out_deleted_and_hidden_comments(self):
        shown = make_comment(self.article, self.alice, 'shown')
        make_comment(self.article, self.alice, 'deleted', state=Comment.DELETED)
        make_comment(self.article, self.bob, 'hidden', state=Comment.HIDDEN)
        self.assertEqual(list(Comment.objects.visible()), [shown])

    def test_the_limit_and_states(self):
        self.assertEqual(Comment.MAX_LENGTH, 1000)
        self.assertEqual({value for value, _ in Comment.STATES}, {'visible', 'deleted', 'hidden'})


class CommentValidationTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.article = make_article()
        self.top = make_comment(self.article, self.alice, 'top level')

    def build(self, **overrides):
        values = {'article': self.article, 'author': self.alice, 'body': 'A comment', **overrides}
        return Comment(**values)

    def test_a_top_level_comment_and_a_reply_to_one_are_valid(self):
        self.build().full_clean()
        self.build(parent=self.top).full_clean()

    def test_a_reply_to_a_reply_is_not_allowed(self):
        reply = make_comment(self.article, self.alice, 'reply', parent=self.top)
        with self.assertRaises(ValidationError) as caught:
            self.build(parent=reply).full_clean()
        self.assertIn('parent', caught.exception.message_dict)

    def test_a_reply_must_be_on_the_same_article(self):
        other = make_article()
        with self.assertRaises(ValidationError) as caught:
            self.build(article=other, parent=self.top).full_clean()
        self.assertIn('parent', caught.exception.message_dict)

    def test_the_body_is_required_even_if_it_is_only_whitespace(self):
        for body in ('', '   ', '\n\t '):
            with self.subTest(body=body):
                with self.assertRaises(ValidationError) as caught:
                    self.build(body=body).full_clean()
                self.assertIn('body', caught.exception.message_dict)

    def test_the_body_has_a_maximum_length(self):
        self.build(body='x' * Comment.MAX_LENGTH).full_clean()
        with self.assertRaises(ValidationError) as caught:
            self.build(body='x' * (Comment.MAX_LENGTH + 1)).full_clean()
        self.assertIn('body', caught.exception.message_dict)

    def test_surrounding_whitespace_is_trimmed(self):
        comment = self.build(body='  hello there \n')
        comment.full_clean()
        self.assertEqual(comment.body, 'hello there')

    def test_an_unknown_state_is_not_valid(self):
        with self.assertRaises(ValidationError) as caught:
            self.build(state='archived').full_clean()
        self.assertIn('state', caught.exception.message_dict)


class CommentCascadeTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.article = make_article()
        self.top = make_comment(self.article, self.alice, 'top')
        self.reply = make_comment(self.article, self.bob, 'reply', parent=self.top)

    def test_deleting_an_author_removes_their_comments_and_the_replies_to_them(self):
        self.alice.delete()
        self.assertEqual(Comment.objects.count(), 0)

    def test_deleting_a_replier_leaves_the_comment_they_replied_to(self):
        self.bob.delete()
        self.assertEqual(list(Comment.objects.all()), [self.top])

    def test_deleting_an_article_removes_its_comments(self):
        self.article.delete()
        self.assertEqual(Comment.objects.count(), 0)
