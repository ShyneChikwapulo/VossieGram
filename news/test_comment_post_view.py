import re

from django.core.cache import cache
from django.test import Client, override_settings

from main.tests import make_user
from news.models import Article, Comment
from news.test_comment_models import make_comment
from news.test_home import HomeTestCase, make_article


@override_settings(COMMENT_RATE_LIMIT=3, COMMENT_RATE_WINDOW=60)
class CommentPostViewTests(HomeTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)
        self.bob = make_user('bob')
        self.article = make_article(title='Worth discussing')
        self.page_url = f'/news/{self.article.pk}/'
        self.url = f'/news/{self.article.pk}/comments'

    def post(self, body='A good point', **extra):
        return self.client.post(self.url, {'body': body, **extra})

    def test_the_address(self):
        from django.urls import reverse
        self.assertEqual(reverse('article-comment', args=[5]), '/news/5/comments')

    def test_it_needs_a_signed_in_user(self):
        self.client.logout()
        response = self.post()
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login-or-register', response['Location'])
        self.assertEqual(Comment.objects.count(), 0)

    def test_only_post_is_allowed(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)

    def test_it_checks_the_csrf_token(self):
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.alice)
        self.assertEqual(strict.post(self.url, {'body': 'hello'}).status_code, 403)
        self.assertEqual(Comment.objects.count(), 0)

    def test_an_unknown_or_hidden_article_is_not_found(self):
        self.assertEqual(self.client.post('/news/999999/comments', {'body': 'hi'}).status_code, 404)
        Article.objects.filter(pk=self.article.pk).update(hidden=True)
        self.assertEqual(self.post().status_code, 404)
        self.assertEqual(Comment.objects.count(), 0)

    def test_a_comment_is_saved_and_you_land_on_it(self):
        response = self.post('A good point')
        comment = Comment.objects.get()
        self.assertRedirects(response, f'{self.page_url}#comment-{comment.pk}', fetch_redirect_response=False)
        self.assertEqual((comment.author, comment.body, comment.article), (self.alice, 'A good point', self.article))
        page = self.client.get(self.page_url)
        self.assertContains(page, 'A good point')
        self.assertContains(page, '1 comment<')

    def test_a_reply_is_saved_under_its_comment(self):
        top = make_comment(self.article, self.bob, 'The first thought')
        self.post('A reply to it', parent=str(top.pk))
        self.assertEqual(Comment.objects.get(body='A reply to it').parent, top)
        html = self.client.get(self.page_url).content.decode()
        self.assertLess(html.index('The first thought'), html.index('A reply to it'))

    def test_a_blank_comment_shows_the_reason_and_keeps_the_page_whole(self):
        make_comment(self.article, self.bob, 'Already here')
        response = self.post('   ')
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, 'Write something first.', status_code=400)
        self.assertContains(response, 'role="alert"', status_code=400)
        self.assertContains(response, 'Already here', status_code=400)
        self.assertEqual(Comment.objects.count(), 1)

    def test_an_overlong_comment_keeps_what_you_wrote_escaped(self):
        draft = '<script>alert(1)</script>' + 'x' * 1000
        response = self.post(draft)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.context['draft'], draft)
        self.assertNotContains(response, '<script>alert(1)</script>', status_code=400)
        self.assertContains(response, '&lt;script&gt;alert(1)&lt;/script&gt;', status_code=400)

    def test_a_bad_parent_is_a_bad_request_that_reopens_that_reply_form(self):
        top = make_comment(self.article, self.bob, 'top')
        reply = make_comment(self.article, self.bob, 'reply', parent=top)
        response = self.post('nope', parent=str(reply.pk))
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, 'reply', status_code=400)
        self.assertEqual(response.context['reply_to'], reply.pk)
        response = self.post('   ', parent=str(top.pk))
        self.assertRegex(response.content.decode(), rf'<details id="reply-{top.pk}"[^>]*\bopen\b')

    def test_too_many_comments_in_a_minute_are_refused_politely(self):
        for number in range(3):
            self.post(f'comment {number}')
        response = self.post('one more')
        self.assertEqual(response.status_code, 429)
        self.assertGreater(int(response['Retry-After']), 0)
        self.assertContains(response, 'too quickly', status_code=429)
        self.assertEqual(Comment.objects.count(), 3)


class CommentFormTests(HomeTestCase):
    def setUp(self):
        super().setUp()
        self.bob = make_user('bob')
        self.article = make_article()
        self.page_url = f'/news/{self.article.pk}/'

    def html(self):
        return self.client.get(self.page_url).content.decode()

    def test_the_page_has_a_comment_form(self):
        response = self.client.get(self.page_url)
        self.assertContains(response, f'action="/news/{self.article.pk}/comments" method="post"')
        self.assertContains(response, 'name="body"')
        self.assertContains(response, 'maxlength="1000"')
        self.assertRegex(response.content.decode(), r'<label for="comment-body"')

    def test_the_form_has_a_csrf_token(self):
        self.assertRegex(
            self.html(), rf'action="/news/{self.article.pk}/comments" method="post"[^>]*>\s*<input type="hidden" name="csrfmiddlewaretoken"',
        )

    def test_only_visible_top_level_comments_get_a_reply_form(self):
        top = make_comment(self.article, self.bob, 'top')
        make_comment(self.article, self.alice, 'a reply', parent=top)
        gone = make_comment(self.article, self.bob, 'gone', state=Comment.DELETED)
        make_comment(self.article, self.alice, 'stays', parent=gone)
        html = self.html()
        self.assertEqual(html.count('name="parent"'), 1)
        self.assertIn(f'name="parent" value="{top.pk}"', html)
        self.assertEqual(html.count(f'action="/news/{self.article.pk}/comments"'), 2)  # the main form and one reply form
