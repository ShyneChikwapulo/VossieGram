from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse

from main.tests import make_user
from news.models import Article, Comment
from news.test_comment_models import make_comment
from news.test_home import HomeTestCase, make_article
from points import rules
from points.models import XPAward
from points.services import total_xp


@override_settings(COMMENT_RATE_LIMIT=100, COMMENT_RATE_WINDOW=60)
class CommentXPTests(HomeTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)
        self.bob = make_user('bob')
        self.article = make_article()
        self.rule = rules.RULES[rules.ARTICLE_COMMENTED]

    def comment(self, body='A thought', parent='', article=None):
        article = article or self.article
        return self.client.post(reverse('article-comment', args=[article.pk]), {'body': body, 'parent': parent})

    def test_the_rule_is_a_small_capped_reward(self):
        self.assertEqual((self.rule.amount, self.rule.daily_cap), (2, 10))

    def test_a_top_level_comment_earns_xp_keyed_by_the_comment(self):
        self.comment('My first comment')
        created = Comment.objects.get()
        award = XPAward.objects.get()
        self.assertEqual(
            (award.user, award.reason, award.amount, award.key),
            (self.alice, rules.ARTICLE_COMMENTED, self.rule.amount, f'comment:{created.pk}'),
        )

    def test_a_reply_to_someone_else_earns_xp(self):
        top = make_comment(self.article, self.bob, 'bobs comment')
        self.comment('A reply to bob', parent=str(top.pk))
        self.assertEqual(total_xp(self.alice), self.rule.amount)

    def test_a_reply_to_your_own_comment_earns_nothing(self):
        mine = make_comment(self.article, self.alice, 'my comment')
        self.comment('Replying to myself', parent=str(mine.pk))
        self.assertEqual(Comment.objects.count(), 2)  # the reply was posted
        self.assertEqual(XPAward.objects.count(), 0)

    def test_each_comment_earns_separately(self):
        self.comment('One')
        self.comment('Two')
        self.assertEqual(total_xp(self.alice), 2 * self.rule.amount)

    def test_comments_stop_earning_at_the_daily_cap(self):
        for number in range(self.rule.daily_cap + 3):
            self.comment(f'Comment number {number}')
        self.assertEqual(Comment.objects.count(), self.rule.daily_cap + 3)
        self.assertEqual(total_xp(self.alice), self.rule.daily_cap * self.rule.amount)

    def test_deleting_a_comment_does_not_take_the_xp_back_or_earn_it_again(self):
        self.comment('Soon gone')
        created = Comment.objects.get()
        self.client.post(reverse('comment-delete', args=[created.pk]))
        self.assertEqual(total_xp(self.alice), self.rule.amount)
        self.comment('Soon gone')  # reposting the same words is refused by the duplicate guard
        self.assertEqual(total_xp(self.alice), self.rule.amount)

    def test_each_person_earns_for_their_own_comments(self):
        self.comment('Alice speaking')
        self.client.force_login(self.bob)
        self.comment('Bob speaking')
        self.assertEqual((total_xp(self.alice), total_xp(self.bob)), (self.rule.amount, self.rule.amount))

    def test_comments_that_are_refused_earn_nothing(self):
        self.comment('   ')
        top = make_comment(self.article, self.bob, 'top')
        reply = make_comment(self.article, self.bob, 'reply', parent=top)
        self.comment('Bad parent', parent=str(reply.pk))
        self.assertEqual(self.client.post(reverse('article-comment', args=[999999]), {'body': 'x'}).status_code, 404)
        Article.objects.filter(pk=self.article.pk).update(hidden=True)
        self.comment('On a hidden article')
        self.assertEqual(XPAward.objects.count(), 0)


@override_settings(COMMENT_RATE_LIMIT=2, COMMENT_RATE_WINDOW=60)
class RateLimitedCommentsEarnNothingTests(HomeTestCase):
    def test_a_comment_refused_by_the_posting_limit_earns_nothing(self):
        cache.clear()
        self.addCleanup(cache.clear)
        article = make_article()
        url = reverse('article-comment', args=[article.pk])
        for number in range(3):
            self.client.post(url, {'body': f'Comment {number}'})
        self.assertEqual(Comment.objects.count(), 2)
        self.assertEqual(XPAward.objects.count(), 2)
