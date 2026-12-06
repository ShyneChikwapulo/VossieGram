import random
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from main.tests import make_user
from news import votes
from news.models import Article, ArticleVote
from news.test_home import make_article

UP, DOWN = ArticleVote.UP, ArticleVote.DOWN


class CastVoteTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.carol = make_user('carol')
        self.article = make_article()

    def counters(self, article=None):
        article = Article.objects.get(pk=(article or self.article).pk)
        return article.upvotes, article.downvotes

    def test_a_first_upvote_is_recorded(self):
        self.assertEqual(votes.cast_vote(self.alice, self.article, UP), UP)
        self.assertEqual(self.counters(), (1, 0))
        self.assertEqual(ArticleVote.objects.get().value, UP)

    def test_a_first_downvote_is_recorded(self):
        self.assertEqual(votes.cast_vote(self.alice, self.article, DOWN), DOWN)
        self.assertEqual(self.counters(), (0, 1))

    def test_voting_the_same_way_again_clears_the_vote(self):
        votes.cast_vote(self.alice, self.article, UP)
        self.assertEqual(votes.cast_vote(self.alice, self.article, UP), 0)
        self.assertEqual(self.counters(), (0, 0))
        self.assertEqual(ArticleVote.objects.count(), 0)

    def test_voting_the_other_way_switches_the_vote(self):
        votes.cast_vote(self.alice, self.article, UP)
        self.assertEqual(votes.cast_vote(self.alice, self.article, DOWN), DOWN)
        self.assertEqual(self.counters(), (0, 1))
        self.assertEqual(ArticleVote.objects.get().value, DOWN)
        self.assertEqual(votes.cast_vote(self.alice, self.article, UP), UP)
        self.assertEqual(self.counters(), (1, 0))
        self.assertEqual(ArticleVote.objects.count(), 1)

    def test_votes_from_different_people_add_up_and_clearing_one_leaves_the_others(self):
        votes.cast_vote(self.alice, self.article, UP)
        votes.cast_vote(self.bob, self.article, UP)
        votes.cast_vote(self.carol, self.article, DOWN)
        self.assertEqual(self.counters(), (2, 1))
        votes.cast_vote(self.alice, self.article, UP)
        self.assertEqual(self.counters(), (1, 1))
        self.assertEqual(ArticleVote.objects.count(), 2)

    def test_other_articles_are_not_affected(self):
        other = make_article()
        votes.cast_vote(self.alice, self.article, UP)
        self.assertEqual(self.counters(other), (0, 0))

    def test_only_up_or_down_are_valid(self):
        for value in (0, 2, -2, 'up', None):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    votes.cast_vote(self.alice, self.article, value)
        self.assertEqual((ArticleVote.objects.count(), self.counters()), (0, (0, 0)))

    def test_the_counters_always_match_the_votes(self):
        rng = random.Random(7)
        people = [self.alice, self.bob, self.carol]
        articles = [self.article, make_article()]
        for _ in range(60):
            votes.cast_vote(rng.choice(people), rng.choice(articles), rng.choice([UP, DOWN]))
            for article in articles:
                article.refresh_from_db()
                self.assertEqual(article.upvotes, article.votes.filter(value=UP).count())
                self.assertEqual(article.downvotes, article.votes.filter(value=DOWN).count())

    def test_a_vote_that_appears_between_the_lookup_and_the_insert_is_handled(self):
        votes.cast_vote(self.alice, self.article, UP)
        real = ArticleVote.objects.get()
        # The first lookup misses the row that another request has just created.
        with mock.patch.object(votes, '_current_vote', side_effect=[None, real]):
            self.assertEqual(votes.cast_vote(self.alice, self.article, UP), 0)
        self.assertEqual(self.counters(), (0, 0))
        self.assertEqual(ArticleVote.objects.count(), 0)


class CounterMaintenanceTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.article = make_article()
        votes.cast_vote(self.alice, self.article, UP)
        votes.cast_vote(self.bob, self.article, DOWN)

    def counters(self):
        article = Article.objects.get(pk=self.article.pk)
        return article.upvotes, article.downvotes

    def test_deleting_a_user_takes_their_votes_out_of_the_counters(self):
        self.alice.delete()
        self.assertEqual(self.counters(), (0, 1))

    def test_deleting_votes_in_bulk_updates_the_counters_too(self):
        ArticleVote.objects.all().delete()
        self.assertEqual(self.counters(), (0, 0))

    def test_deleting_an_article_with_votes_works(self):
        self.article.delete()
        self.assertEqual(ArticleVote.objects.count(), 0)

    def test_a_counter_that_is_out_of_step_never_goes_below_zero(self):
        Article.objects.filter(pk=self.article.pk).update(upvotes=0)
        votes.cast_vote(self.alice, self.article, UP)  # clears alice's vote
        self.assertEqual(self.counters(), (0, 1))
