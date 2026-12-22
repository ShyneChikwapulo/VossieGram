from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from main.tests import make_user
from news.models import Article
from news.test_home import make_article
from points import rules
from points.models import XPAward
from points.services import total_xp


class VoteXPTests(TestCase):
    def setUp(self):
        cache.clear()
        self.alice = make_user('alice')
        self.client.force_login(self.alice)
        self.article = make_article()
        self.rule = rules.RULES[rules.ARTICLE_VOTED]

    def vote(self, article=None, value='up'):
        article = article or self.article
        return self.client.post(reverse('article-vote', args=[article.pk]), {'value': value})

    def test_the_rule_is_a_small_capped_reward(self):
        self.assertEqual((self.rule.amount, self.rule.daily_cap), (1, 10))

    def test_a_first_vote_earns_xp_up_or_down(self):
        self.vote(value='up')
        award = XPAward.objects.get()
        self.assertEqual(
            (award.user, award.reason, award.amount, award.key),
            (self.alice, rules.ARTICLE_VOTED, self.rule.amount, f'vote:{self.article.pk}'),
        )
        other = make_article()
        self.vote(other, 'down')
        self.assertEqual(total_xp(self.alice), 2 * self.rule.amount)

    def test_clearing_a_vote_earns_nothing(self):
        self.vote()
        self.vote()  # clears it
        self.assertEqual(total_xp(self.alice), self.rule.amount)

    def test_clearing_and_voting_again_does_not_earn_it_twice(self):
        for _ in range(4):
            self.vote()
        self.assertEqual(total_xp(self.alice), self.rule.amount)
        self.assertEqual(XPAward.objects.count(), 1)

    def test_switching_a_vote_does_not_earn_it_twice(self):
        self.vote(value='up')
        self.vote(value='down')
        self.assertEqual(total_xp(self.alice), self.rule.amount)

    def test_each_different_article_earns_until_the_daily_cap(self):
        for _ in range(self.rule.daily_cap + 2):
            self.vote(make_article())
        self.assertEqual(total_xp(self.alice), self.rule.daily_cap * self.rule.amount)

    def test_each_person_earns_for_their_own_vote(self):
        self.vote()
        bob = make_user('bob')
        self.client.force_login(bob)
        self.vote()
        self.assertEqual((total_xp(self.alice), total_xp(bob)), (self.rule.amount, self.rule.amount))

    def test_requests_that_record_no_vote_earn_nothing(self):
        url = reverse('article-vote', args=[self.article.pk])
        self.assertEqual(self.client.post(url, {'value': 'sideways'}).status_code, 400)
        self.assertEqual(self.client.post(reverse('article-vote', args=[999999]), {'value': 'up'}).status_code, 404)
        Article.objects.filter(pk=self.article.pk).update(hidden=True)
        self.assertEqual(self.client.post(url, {'value': 'up'}).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.post(url, {'value': 'up'}).status_code, 302)
        self.assertEqual(XPAward.objects.count(), 0)
