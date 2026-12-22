from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse

from main.tests import make_user
from news.models import Article, ArticleVote
from news.test_home import make_article


class VoteViewTests(TestCase):
    def setUp(self):
        cache.clear()
        self.alice = make_user('alice')
        self.client.force_login(self.alice)
        self.article = make_article()
        self.url = reverse('article-vote', args=[self.article.pk])

    def vote(self, value='up', **extra):
        return self.client.post(self.url, {'value': value, **extra})

    def counters(self):
        article = Article.objects.get(pk=self.article.pk)
        return article.upvotes, article.downvotes

    def test_the_address(self):
        self.assertEqual(reverse('article-vote', args=[5]), '/news/5/vote')

    def test_it_needs_a_signed_in_user(self):
        self.client.logout()
        response = self.vote()
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login-or-register', response['Location'])
        self.assertEqual(ArticleVote.objects.count(), 0)

    def test_only_post_is_allowed(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.assertEqual(ArticleVote.objects.count(), 0)

    def test_it_checks_the_csrf_token(self):
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.alice)
        self.assertEqual(strict.post(self.url, {'value': 'up'}).status_code, 403)
        self.assertEqual(ArticleVote.objects.count(), 0)

    def test_an_upvote_is_recorded_and_returns_home(self):
        response = self.vote('up')
        self.assertRedirects(response, '/', fetch_redirect_response=False)
        self.assertEqual(self.counters(), (1, 0))
        self.assertEqual(ArticleVote.objects.get().user, self.alice)

    def test_a_downvote_is_recorded(self):
        self.vote('down')
        self.assertEqual(self.counters(), (0, 1))

    def test_voting_again_clears_and_the_other_way_switches(self):
        self.vote('up')
        self.vote('up')
        self.assertEqual(self.counters(), (0, 0))
        self.vote('up')
        self.vote('down')
        self.assertEqual(self.counters(), (0, 1))

    def test_a_missing_or_unknown_value_is_a_bad_request(self):
        for data in ({}, {'value': ''}, {'value': 'sideways'}, {'value': '1'}, {'value': 'UP'}):
            with self.subTest(data=data):
                self.assertEqual(self.client.post(self.url, data).status_code, 400)
        self.assertEqual(ArticleVote.objects.count(), 0)

    def test_an_unknown_article_is_not_found(self):
        response = self.client.post(reverse('article-vote', args=[999999]), {'value': 'up'})
        self.assertEqual(response.status_code, 404)

    def test_a_hidden_article_cannot_be_voted_on(self):
        Article.objects.filter(pk=self.article.pk).update(hidden=True)
        self.assertEqual(self.vote().status_code, 404)
        self.assertEqual(ArticleVote.objects.count(), 0)

    def test_the_vote_returns_to_a_safe_next_address(self):
        response = self.vote(next='/?topic=python&page=2')
        self.assertRedirects(response, '/?topic=python&page=2', fetch_redirect_response=False)

    def test_an_address_on_another_site_is_ignored(self):
        for target in ('https://evil.example/', '//evil.example/', 'javascript:alert(1)'):
            with self.subTest(target=target):
                self.assertRedirects(self.vote(next=target), '/', fetch_redirect_response=False)

    def test_each_person_has_their_own_vote(self):
        self.vote('up')
        bob = make_user('bob')
        self.client.force_login(bob)
        self.vote('down')
        self.assertEqual(self.counters(), (1, 1))
        self.assertEqual(ArticleVote.objects.count(), 2)
