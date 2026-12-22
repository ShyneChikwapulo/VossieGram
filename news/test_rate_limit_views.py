from django.conf import settings
from django.core.cache import cache
from django.test import TestCase, override_settings

from main.tests import make_user
from news.models import ArticleVote, Bookmark, Report
from news.test_comment_models import make_comment
from news.test_home import make_article
from points.models import XPAward

SLOW_DOWN = 'You are going too fast. Please wait a moment and try again.'


class DefaultLimitTests(TestCase):
    def test_the_defaults(self):
        self.assertEqual((settings.VOTE_RATE_LIMIT, settings.VOTE_RATE_WINDOW), (30, 60))
        self.assertEqual((settings.SAVE_RATE_LIMIT, settings.SAVE_RATE_WINDOW), (30, 60))
        self.assertEqual((settings.REPORT_RATE_LIMIT, settings.REPORT_RATE_WINDOW), (10, 3600))


@override_settings(VOTE_RATE_LIMIT=2, SAVE_RATE_LIMIT=2, REPORT_RATE_LIMIT=2)
class RateLimitViewTests(TestCase):
    def setUp(self):
        cache.clear()
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.articles = [make_article() for _ in range(3)]
        self.client.force_login(self.alice)

    def vote(self, article, value='up'):
        return self.client.post(f'/news/{article.pk}/vote', {'value': value}, follow=True)

    def save(self, article):
        return self.client.post(f'/news/{article.pk}/save', follow=True)

    def report(self, url):
        return self.client.post(url, {'reason': 'spam'}, follow=True)

    def test_a_vote_over_the_limit_changes_and_earns_nothing(self):
        for article in self.articles[:2]:
            self.assertNotContains(self.vote(article), SLOW_DOWN)
        self.assertContains(self.vote(self.articles[2]), SLOW_DOWN)
        self.assertEqual(ArticleVote.objects.count(), 2)
        self.assertEqual(XPAward.objects.filter(user=self.alice).count(), 2)

    def test_an_invalid_vote_does_not_use_up_the_allowance(self):
        for _ in range(3):
            self.vote(self.articles[0], 'sideways')
        self.assertNotContains(self.vote(self.articles[0]), SLOW_DOWN)

    def test_a_save_over_the_limit_is_not_made(self):
        for article in self.articles[:2]:
            self.save(article)
        self.assertContains(self.save(self.articles[2]), SLOW_DOWN)
        self.assertEqual(Bookmark.objects.count(), 2)

    def test_comment_and_article_reports_share_one_limit(self):
        comment = make_comment(self.articles[0], self.bob, 'questionable')
        self.report(f'/news/comments/{comment.pk}/report')
        self.report(f'/news/{self.articles[0].pk}/report')
        self.assertContains(self.report(f'/news/{self.articles[1].pk}/report'), SLOW_DOWN)
        self.assertEqual(Report.objects.count(), 2)

    def test_a_refused_report_does_not_use_up_the_allowance(self):
        url = f'/news/{self.articles[0].pk}/report'
        for _ in range(3):
            self.report(url)
        self.assertNotContains(self.report(f'/news/{self.articles[1].pk}/report'), SLOW_DOWN)

    def test_using_up_votes_does_not_block_saving(self):
        for article in self.articles:
            self.vote(article)
        self.assertNotContains(self.save(self.articles[0]), SLOW_DOWN)

    def test_one_persons_votes_do_not_limit_another(self):
        for article in self.articles:
            self.vote(article)
        self.client.force_login(self.bob)
        self.assertNotContains(self.vote(self.articles[0]), SLOW_DOWN)
