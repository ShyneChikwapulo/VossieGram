from datetime import timedelta

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from main.tests import make_user
from news.models import ArticleVote, Bookmark
from news.test_home import make_article


class ArticleCounterTests(TestCase):
    def test_an_article_starts_with_no_votes(self):
        article = make_article()
        self.assertEqual((article.upvotes, article.downvotes, article.score), (0, 0, 0))

    def test_the_score_is_upvotes_minus_downvotes_and_can_be_negative(self):
        article = make_article(upvotes=5, downvotes=2)
        self.assertEqual(article.score, 3)
        self.assertEqual(make_article(upvotes=1, downvotes=4).score, -3)


class ArticleVoteTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.article = make_article()

    def test_a_vote_records_who_voted_how_on_what(self):
        vote = ArticleVote.objects.create(user=self.alice, article=self.article, value=ArticleVote.UP)
        self.assertEqual((vote.user, vote.article, vote.value), (self.alice, self.article, 1))
        self.assertEqual(list(self.alice.article_votes.all()), [vote])
        self.assertEqual(list(self.article.votes.all()), [vote])

    def test_the_constants_match_the_stored_values(self):
        self.assertEqual((ArticleVote.UP, ArticleVote.DOWN), (1, -1))

    def test_a_person_can_vote_once_per_article(self):
        ArticleVote.objects.create(user=self.alice, article=self.article, value=1)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ArticleVote.objects.create(user=self.alice, article=self.article, value=-1)

    def test_different_people_and_different_articles_are_independent(self):
        other = make_article()
        ArticleVote.objects.create(user=self.alice, article=self.article, value=1)
        ArticleVote.objects.create(user=self.bob, article=self.article, value=-1)
        ArticleVote.objects.create(user=self.alice, article=other, value=1)
        self.assertEqual(ArticleVote.objects.count(), 3)

    def test_only_up_or_down_are_valid_values(self):
        for value in (0, 2, -2):
            with self.subTest(value=value):
                with self.assertRaises(IntegrityError):
                    with transaction.atomic():
                        ArticleVote.objects.create(user=self.alice, article=self.article, value=value)

    def test_deleting_a_user_or_an_article_removes_their_votes(self):
        other = make_article()
        ArticleVote.objects.create(user=self.alice, article=self.article, value=1)
        ArticleVote.objects.create(user=self.bob, article=other, value=1)
        self.alice.delete()
        self.assertEqual(ArticleVote.objects.count(), 1)
        other.delete()
        self.assertEqual(ArticleVote.objects.count(), 0)


class BookmarkTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.article = make_article()

    def test_a_bookmark_records_who_saved_what(self):
        bookmark = Bookmark.objects.create(user=self.alice, article=self.article)
        self.assertEqual(list(self.alice.article_bookmarks.all()), [bookmark])
        self.assertEqual(list(self.article.bookmarks.all()), [bookmark])

    def test_an_article_can_be_saved_once_per_person(self):
        Bookmark.objects.create(user=self.alice, article=self.article)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Bookmark.objects.create(user=self.alice, article=self.article)

    def test_the_latest_saved_comes_first(self):
        now = timezone.now()
        older = Bookmark.objects.create(user=self.alice, article=self.article, created_at=now - timedelta(days=1))
        newer = Bookmark.objects.create(user=self.alice, article=make_article(), created_at=now)
        self.assertEqual(list(Bookmark.objects.all()), [newer, older])

    def test_deleting_a_user_or_an_article_removes_their_bookmarks(self):
        other = make_article()
        Bookmark.objects.create(user=self.alice, article=self.article)
        Bookmark.objects.create(user=make_user('bob'), article=other)
        self.alice.delete()
        self.assertEqual(Bookmark.objects.count(), 1)
        other.delete()
        self.assertEqual(Bookmark.objects.count(), 0)
