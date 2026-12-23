from datetime import timedelta

from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from news.models import Comment
from news.test_comment_models import make_comment
from news.test_home import HomeTestCase, make_article
from news.test_moderation import make_moderator
from news.test_moderation_models import make_report
from main.tests import make_user


class DiscussionPagesTestCase(HomeTestCase):
    def setUp(self):
        cache.clear()
        super().setUp()
        self.bob = make_user('bob')
        self.start = timezone.now() - timedelta(days=1)
        self.article = make_article(published_at=self.start)
        self.url = f'/news/{self.article.pk}/'
        self.tops = [self.add(f'thread {number:02d}', number) for number in range(25)]

    def add(self, body, minute, author=None, **overrides):
        return make_comment(
            self.article, author or self.bob, body, created_at=self.start + timedelta(minutes=minute), **overrides,
        )

    def show(self, **params):
        return self.client.get(self.url, params)

    def bodies(self, response):
        return [thread.comment.body for thread in response.context['threads']]


class PagingTests(DiscussionPagesTestCase):
    def test_the_first_page_holds_twenty_threads_and_counts_every_comment(self):
        response = self.show()
        self.assertEqual(self.bodies(response), [f'thread {n:02d}' for n in range(20)])
        self.assertContains(response, '25 comments')

    def test_the_second_page_has_the_rest(self):
        self.assertEqual(self.bodies(self.show(page=2)), [f'thread {n:02d}' for n in range(20, 25)])

    def test_replies_travel_with_their_thread(self):
        self.add('a late reply', 100, parent=self.tops[0])
        first = self.show()
        self.assertEqual(len(first.context['threads']), 20)
        self.assertContains(first, 'a late reply')
        self.assertNotContains(self.show(page=2), 'a late reply')

    def test_the_pages_link_to_each_other(self):
        self.assertContains(self.show(), 'href="?page=2#comments"')
        self.assertContains(self.show(page=2), 'href="?page=1#comments"')

    def test_bad_page_numbers_are_clamped(self):
        for raw, expected in (('x', 1), ('0', 1), ('99', 2)):
            with self.subTest(raw=raw):
                self.assertEqual(self.show(page=raw).context['page'].number, expected)

    def test_a_removed_comment_with_no_replies_takes_no_place(self):
        for comment in self.tops[:3]:
            Comment.objects.filter(pk=comment.pk).update(state=Comment.DELETED)
        self.assertEqual(self.bodies(self.show()), [f'thread {n:02d}' for n in range(3, 23)])

    def test_asking_for_a_comment_shows_its_page(self):
        reply = self.add('deep reply', 101, parent=self.tops[22])
        for target in (self.tops[22], reply):
            with self.subTest(target=target.body):
                self.assertEqual(self.show(comment=target.pk).context['page'].number, 2)

    def test_a_comment_from_another_article_is_ignored(self):
        other = make_comment(make_article(), self.bob, 'elsewhere')
        self.assertEqual(self.show(comment=other.pk).context['page'].number, 1)

    def test_queries_do_not_grow_with_the_discussion(self):
        def count():
            with CaptureQueriesContext(connection) as context:
                self.assertEqual(len(self.show().context['threads']), 20)
            return len(context)

        few = count()
        for number in range(30):
            self.add(f'more {number}', 200 + number)
        self.assertEqual(count(), few)


class LandingOnTheRightPageTests(DiscussionPagesTestCase):
    def test_a_new_comment_lands_on_the_last_page(self):
        response = self.client.post(f'{self.url}comments', {'body': 'brand new'})
        new = Comment.objects.get(body='brand new')
        self.assertEqual(response['Location'], f'{self.url}?page=2#comment-{new.pk}')

    def test_a_reply_lands_on_its_threads_page(self):
        response = self.client.post(f'{self.url}comments', {'body': 'hi', 'parent': self.tops[21].pk})
        new = Comment.objects.get(body='hi')
        self.assertEqual(response['Location'], f'{self.url}?page=2#comment-{new.pk}')

    def test_reporting_returns_to_the_comments_page(self):
        target = self.tops[21]
        response = self.client.post(f'/news/comments/{target.pk}/report', {'reason': 'spam'})
        self.assertEqual(response['Location'], f'{self.url}?page=2#comment-{target.pk}')

    def test_deleting_returns_to_the_same_page(self):
        mine = self.add('mine', 300, author=self.alice)
        response = self.client.post(f'/news/comments/{mine.pk}/delete')
        self.assertEqual(response['Location'], f'{self.url}?page=2#comments')

    def test_a_refused_reply_keeps_its_text_on_the_threads_page(self):
        parent = self.tops[21]
        response = self.client.post(f'{self.url}comments', {'body': 'x' * 1001, 'parent': parent.pk})
        self.assertEqual(response.status_code, 400)
        self.assertEqual((response.context['page'].number, response.context['draft_for']), (2, parent.pk))

    def test_the_moderation_queue_links_to_the_reported_comment(self):
        target = self.tops[21]
        make_report(self.alice, comment=target)
        self.client.force_login(make_moderator('mod'))
        self.assertContains(
            self.client.get('/moderation/'), f'href="{self.url}?comment={target.pk}#comment-{target.pk}"',
        )
