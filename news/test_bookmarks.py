from datetime import timedelta

from django.core.cache import cache
from django.db import connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from main.tests import make_user
from news import bookmarks
from news.models import Article, Bookmark
from news.test_home import make_article
from news.views import PAGE_SIZE


class ToggleBookmarkTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.article = make_article()

    def test_the_first_call_saves_and_the_second_unsaves(self):
        self.assertTrue(bookmarks.toggle_bookmark(self.alice, self.article))
        self.assertEqual(Bookmark.objects.count(), 1)
        self.assertFalse(bookmarks.toggle_bookmark(self.alice, self.article))
        self.assertEqual(Bookmark.objects.count(), 0)

    def test_people_and_articles_are_independent(self):
        bob = make_user('bob')
        other = make_article()
        bookmarks.toggle_bookmark(self.alice, self.article)
        bookmarks.toggle_bookmark(bob, self.article)
        bookmarks.toggle_bookmark(self.alice, other)
        self.assertEqual(Bookmark.objects.count(), 3)
        bookmarks.toggle_bookmark(self.alice, self.article)
        self.assertEqual(Bookmark.objects.count(), 2)
        self.assertTrue(Bookmark.objects.filter(user=bob, article=self.article).exists())


class SaveViewTests(TestCase):
    def setUp(self):
        cache.clear()
        self.alice = make_user('alice')
        self.client.force_login(self.alice)
        self.article = make_article()
        self.url = reverse('article-save', args=[self.article.pk])

    def test_the_address(self):
        self.assertEqual(reverse('article-save', args=[5]), '/news/5/save')

    def test_it_needs_a_signed_in_user(self):
        self.client.logout()
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login-or-register', response['Location'])
        self.assertEqual(Bookmark.objects.count(), 0)

    def test_only_post_is_allowed(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.assertEqual(Bookmark.objects.count(), 0)

    def test_it_checks_the_csrf_token(self):
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.alice)
        self.assertEqual(strict.post(self.url).status_code, 403)
        self.assertEqual(Bookmark.objects.count(), 0)

    def test_saving_then_saving_again_removes_it(self):
        response = self.client.post(self.url)
        self.assertRedirects(response, '/', fetch_redirect_response=False)
        self.assertTrue(Bookmark.objects.filter(user=self.alice, article=self.article).exists())
        self.client.post(self.url)
        self.assertEqual(Bookmark.objects.count(), 0)

    def test_an_unknown_or_hidden_article_is_not_found(self):
        self.assertEqual(self.client.post(reverse('article-save', args=[999999])).status_code, 404)
        Article.objects.filter(pk=self.article.pk).update(hidden=True)
        self.assertEqual(self.client.post(self.url).status_code, 404)
        self.assertEqual(Bookmark.objects.count(), 0)

    def test_it_returns_to_a_safe_next_address_only(self):
        self.assertRedirects(
            self.client.post(self.url, {'next': '/?topic=ai'}), '/?topic=ai', fetch_redirect_response=False,
        )
        for target in ('https://evil.example/', '//evil.example/', 'javascript:alert(1)'):
            with self.subTest(target=target):
                self.assertRedirects(self.client.post(self.url, {'next': target}), '/', fetch_redirect_response=False)

    def test_each_person_saves_for_themselves(self):
        self.client.post(self.url)
        self.client.force_login(make_user('bob'))
        self.client.post(self.url)
        self.assertEqual(Bookmark.objects.count(), 2)


class SavedPageTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.client.force_login(self.alice)

    def save(self, article, user=None, when=None):
        return Bookmark.objects.create(user=user or self.alice, article=article, created_at=when or timezone.now())

    def get(self, **params):
        return self.client.get('/saved/', params)

    def titles(self, response):
        return [bookmark.article.title for bookmark in response.context['page']]

    def test_the_address(self):
        self.assertEqual(reverse('saved'), '/saved/')

    def test_it_needs_a_signed_in_user(self):
        self.client.logout()
        response = self.get()
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login-or-register', response['Location'])

    def test_only_get_is_allowed(self):
        self.assertEqual(self.client.post('/saved/').status_code, 405)

    def test_it_shows_what_you_saved_most_recently_saved_first(self):
        now = timezone.now()
        newer_article = make_article(title='Published later', published_at=now)
        older_article = make_article(title='Published earlier', published_at=now - timedelta(days=3))
        self.save(newer_article, when=now - timedelta(hours=2))
        self.save(older_article, when=now - timedelta(hours=1))
        response = self.get()
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'news/saved.html')
        self.assertEqual(self.titles(response), ['Published earlier', 'Published later'])

    def test_it_leaves_out_hidden_articles_and_other_peoples_saves(self):
        mine = make_article(title='Mine')
        hidden = make_article(title='Hidden', hidden=True)
        theirs = make_article(title='Theirs')
        self.save(mine)
        self.save(hidden)
        self.save(theirs, user=make_user('bob'))
        self.assertEqual(self.titles(self.get()), ['Mine'])

    def test_the_card_is_the_same_as_on_home(self):
        self.save(make_article(title='Saved for later', url='https://example.com/later'))
        response = self.get()
        self.assertContains(response, 'Saved for later')
        self.assertContains(response, 'href="https://example.com/later"')
        self.assertContains(response, 'rel="noopener noreferrer"')

    def test_with_nothing_saved_it_explains_how_to_save(self):
        self.assertContains(self.get(), 'You have not saved anything yet')

    def test_saved_articles_are_paged_like_the_feed(self):
        now = timezone.now()
        for number in range(PAGE_SIZE + 5):
            self.save(make_article(title=f'Saved {number:02d}'), when=now - timedelta(minutes=number))
        first, second = self.get(), self.get(page=2)
        self.assertEqual(len(first.context['page']), PAGE_SIZE)
        self.assertEqual((first.context['prev_url'], first.context['next_url']), (None, '/saved/?page=2'))
        self.assertEqual(self.titles(second), [f'Saved {n:02d}' for n in range(PAGE_SIZE, PAGE_SIZE + 5)])
        self.assertEqual((second.context['prev_url'], second.context['next_url']), ('/saved/', None))
        for value in ('x', 0, -3):
            self.assertEqual(self.get(page=value).context['page'].number, 1)
        self.assertEqual(self.get(page=99).context['page'].number, 2)

    def count_queries(self):
        with CaptureQueriesContext(connection) as context:
            self.assertEqual(self.get().status_code, 200)
        return len(context)

    def test_the_number_of_queries_does_not_grow_with_the_number_saved(self):
        for _ in range(3):
            self.save(make_article(topics=['python', 'web']))
        few = self.count_queries()
        for _ in range(12):
            self.save(make_article(topics=['ai', 'security']))
        self.assertEqual(self.count_queries(), few)
