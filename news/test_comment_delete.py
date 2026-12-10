from django.core.cache import cache
from django.test import Client
from django.urls import reverse

from main.tests import make_user
from news import commenting
from news.models import Article, Comment
from news.test_comment_models import make_comment
from news.test_home import HomeTestCase, make_article


class DeleteCommentServiceTests(HomeTestCase):
    def setUp(self):
        super().setUp()
        self.bob = make_user('bob')
        self.article = make_article()
        self.mine = make_comment(self.article, self.alice, 'my words')

    def state(self, comment):
        return Comment.objects.get(pk=comment.pk).state

    def test_an_author_can_delete_their_own_visible_comment(self):
        result = commenting.delete_comment(self.alice, self.mine.pk)
        self.assertEqual(result.pk, self.mine.pk)
        self.assertEqual(self.state(self.mine), Comment.DELETED)

    def test_nobody_else_can_delete_it(self):
        with self.assertRaises(Comment.DoesNotExist):
            commenting.delete_comment(self.bob, self.mine.pk)
        self.assertEqual(self.state(self.mine), Comment.VISIBLE)

    def test_an_unknown_comment_does_not_exist(self):
        with self.assertRaises(Comment.DoesNotExist):
            commenting.delete_comment(self.alice, 999999)

    def test_deleting_twice_changes_nothing_more(self):
        commenting.delete_comment(self.alice, self.mine.pk)
        commenting.delete_comment(self.alice, self.mine.pk)
        self.assertEqual(self.state(self.mine), Comment.DELETED)

    def test_a_comment_hidden_by_a_moderator_stays_hidden(self):
        Comment.objects.filter(pk=self.mine.pk).update(state=Comment.HIDDEN)
        commenting.delete_comment(self.alice, self.mine.pk)
        self.assertEqual(self.state(self.mine), Comment.HIDDEN)


class DeleteCommentViewTests(HomeTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)
        self.bob = make_user('bob')
        self.article = make_article()
        self.page_url = f'/news/{self.article.pk}/'
        self.mine = make_comment(self.article, self.alice, 'my own words')
        self.theirs = make_comment(self.article, self.bob, 'bobs words')

    def delete(self, comment=None):
        return self.client.post(reverse('comment-delete', args=[(comment or self.mine).pk]))

    def state(self, comment):
        return Comment.objects.get(pk=comment.pk).state

    def test_the_address(self):
        self.assertEqual(reverse('comment-delete', args=[5]), '/news/comments/5/delete')

    def test_it_needs_a_signed_in_user(self):
        self.client.logout()
        response = self.delete()
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login-or-register', response['Location'])
        self.assertEqual(self.state(self.mine), Comment.VISIBLE)

    def test_only_post_is_allowed(self):
        self.assertEqual(self.client.get(f'/news/comments/{self.mine.pk}/delete').status_code, 405)
        self.assertEqual(self.state(self.mine), Comment.VISIBLE)

    def test_it_checks_the_csrf_token(self):
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.alice)
        self.assertEqual(strict.post(f'/news/comments/{self.mine.pk}/delete').status_code, 403)
        self.assertEqual(self.state(self.mine), Comment.VISIBLE)

    def test_deleting_your_comment_returns_to_the_discussion_and_removes_it_from_view(self):
        response = self.delete()
        self.assertRedirects(response, f'{self.page_url}#comments', fetch_redirect_response=False)
        self.assertEqual(self.state(self.mine), Comment.DELETED)
        page = self.client.get(self.page_url)
        self.assertNotContains(page, 'my own words')
        self.assertContains(page, '1 comment<')

    def test_replies_stay_under_a_deleted_comment_which_becomes_a_placeholder(self):
        make_comment(self.article, self.bob, 'a reply that stays', parent=self.mine)
        self.delete()
        page = self.client.get(self.page_url)
        self.assertContains(page, '[deleted]')
        self.assertContains(page, 'a reply that stays')
        self.assertNotContains(page, 'my own words')

    def test_someone_elses_comment_cannot_be_deleted_and_looks_like_it_does_not_exist(self):
        self.assertEqual(self.delete(self.theirs).status_code, 404)
        self.assertEqual(self.state(self.theirs), Comment.VISIBLE)

    def test_an_unknown_comment_is_not_found(self):
        self.assertEqual(self.client.post('/news/comments/999999/delete').status_code, 404)

    def test_a_moderated_comment_stays_hidden(self):
        Comment.objects.filter(pk=self.mine.pk).update(state=Comment.HIDDEN)
        self.assertRedirects(self.delete(), f'{self.page_url}#comments', fetch_redirect_response=False)
        self.assertEqual(self.state(self.mine), Comment.HIDDEN)

    def test_deleting_on_an_article_that_is_now_hidden_goes_home_instead(self):
        Article.objects.filter(pk=self.article.pk).update(hidden=True)
        self.assertRedirects(self.delete(), '/', fetch_redirect_response=False)
        self.assertEqual(self.state(self.mine), Comment.DELETED)


class DeleteControlTests(HomeTestCase):
    def setUp(self):
        super().setUp()
        self.bob = make_user('bob')
        self.article = make_article()
        self.mine = make_comment(self.article, self.alice, 'my own words')
        self.theirs = make_comment(self.article, self.bob, 'bobs words')
        self.mine_reply = make_comment(self.article, self.alice, 'my reply', parent=self.theirs)

    def html(self):
        return self.client.get(f'/news/{self.article.pk}/').content.decode()

    def test_only_your_own_comments_and_replies_have_a_delete_form(self):
        html = self.html()
        self.assertIn(f'action="/news/comments/{self.mine.pk}/delete"', html)
        self.assertIn(f'action="/news/comments/{self.mine_reply.pk}/delete"', html)
        self.assertNotIn(f'action="/news/comments/{self.theirs.pk}/delete"', html)

    def test_deleting_asks_for_confirmation_without_javascript(self):
        html = self.html()
        self.assertEqual(html.count('Yes, delete'), 2)
        self.assertRegex(html, r'<summary[^>]*>\s*Delete\s*</summary>')

    def test_the_delete_form_has_a_csrf_token(self):
        self.assertRegex(
            self.html(),
            rf'action="/news/comments/{self.mine.pk}/delete" method="post"[^>]*>\s*<input type="hidden" name="csrfmiddlewaretoken"',
        )
