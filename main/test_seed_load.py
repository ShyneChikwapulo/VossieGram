from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db.models import Count, Q
from django.test import TestCase, override_settings
from django.utils import timezone

from chat.models import Thread
from main.models import Profile
from main.tests import make_user
from news.models import Article, ArticleVote, Bookmark, Comment
from news.test_home import make_article
from points.models import XPAward

SIZES = {'users': 20, 'articles': 30, 'votes': 200, 'comments': 100, 'saves': 40, 'xp': 100}


def load_users():
    return Profile.objects.filter(user__username__startswith='load_')


def load_articles():
    return Article.objects.filter(source='load')


@override_settings(DEBUG=True)
class SeedLoadTests(TestCase):
    def seed(self, **options):
        call_command('seed_load', stdout=StringIO(), **{**SIZES, **options})

    def test_it_creates_the_amounts_asked_for(self):
        self.seed()
        self.assertEqual(
            (load_users().count(), load_articles().count(), ArticleVote.objects.count(),
             Comment.objects.count(), Bookmark.objects.count(), XPAward.objects.count()),
            (20, 30, 200, 100, 40, 100),
        )

    def test_load_users_can_sign_in(self):
        self.seed()
        self.assertTrue(self.client.login(username='load_000001', password='vossiegram-load'))
        self.assertEqual(self.client.get('/').status_code, 200)

    def test_vote_counters_match_the_votes(self):
        self.seed()
        counted = load_articles().annotate(
            ups=Count('votes', filter=Q(votes__value=1)), downs=Count('votes', filter=Q(votes__value=-1)),
        )
        for article in counted:
            self.assertEqual((article.upvotes, article.downvotes), (article.ups, article.downs))

    def test_threads_obey_the_comment_rules(self):
        self.seed()
        replies = Comment.objects.filter(parent__isnull=False).select_related('parent', 'article')
        self.assertTrue(replies)
        for reply in replies:
            self.assertIsNone(reply.parent.parent_id)
            self.assertEqual(reply.parent.article_id, reply.article_id)
            self.assertGreaterEqual(reply.created_at, reply.parent.created_at)
        for comment in Comment.objects.select_related('article'):
            self.assertGreaterEqual(comment.created_at, comment.article.published_at)
            self.assertLessEqual(comment.created_at, timezone.now())

    def test_the_newest_article_has_a_busy_discussion(self):
        self.seed()
        newest = load_articles().order_by('-published_at').first()
        self.assertGreaterEqual(newest.comments.count(), SIZES['comments'] // 10)

    def test_articles_have_topics_and_past_dates(self):
        self.seed()
        self.assertFalse(load_articles().filter(topics__isnull=True).exists())
        self.assertFalse(load_articles().filter(published_at__gt=timezone.now()).exists())
        self.assertGreater(len({article.published_at.date() for article in load_articles()}), 5)

    def test_it_pairs_people_up_to_chat(self):
        self.seed()
        self.assertEqual(Thread.objects.filter(first_person__username__startswith='load_').count(), 10)

    def test_the_same_seed_gives_the_same_data(self):
        def snapshot():
            return list(load_articles().order_by('external_id').values_list('external_id', 'upvotes', 'downvotes'))

        self.seed(seed=7)
        first = snapshot()
        self.seed(seed=7, reset=True)
        self.assertEqual(snapshot(), first)

    def test_reset_leaves_everything_else_alone(self):
        keeper = make_user('keeper')
        article = make_article()
        ArticleVote.objects.create(user=keeper, article=article, value=1)
        self.seed()
        self.seed(reset=True)
        self.assertEqual(load_users().count(), 20)
        self.assertTrue(Article.objects.filter(pk=article.pk).exists())
        self.assertEqual(ArticleVote.objects.filter(user=keeper).count(), 1)

    def test_it_will_not_pile_more_on_top(self):
        self.seed()
        with self.assertRaisesRegex(CommandError, '--reset'):
            self.seed()

    @override_settings(DEBUG=False)
    def test_it_is_refused_outside_development(self):
        with self.assertRaisesRegex(CommandError, 'development'):
            self.seed()

    @override_settings(DEBUG=False)
    def test_forcing_it_needs_a_password_that_is_not_the_public_one(self):
        with self.assertRaisesRegex(CommandError, '--password'):
            self.seed(force=True)
        self.seed(force=True, password='a-private-one-42')
        self.assertTrue(self.client.login(username='load_000001', password='a-private-one-42'))

    def test_impossible_amounts_are_refused(self):
        with self.assertRaisesRegex(CommandError, 'votes'):
            self.seed(votes=SIZES['users'] * SIZES['articles'] + 1)
