from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from main.tests import make_user
from news.models import Article, Comment
from news.test_comment_models import make_comment
from news.test_home import HomeTestCase, make_article


class ArticlePageTests(HomeTestCase):
    def setUp(self):
        super().setUp()
        self.bob = make_user('bob')
        self.article = make_article(title='Worth discussing', url='https://example.com/discuss', summary='A summary.')
        self.url = f'/news/{self.article.pk}/'

    def page(self):
        return self.client.get(self.url)

    def test_the_address(self):
        self.assertEqual(reverse('article', args=[5]), '/news/5/')

    def test_it_needs_a_signed_in_user(self):
        self.client.logout()
        response = self.page()
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login-or-register', response['Location'])

    def test_only_get_is_allowed(self):
        self.assertEqual(self.client.post(self.url).status_code, 405)

    def test_an_unknown_or_hidden_article_is_not_found(self):
        self.assertEqual(self.client.get('/news/999999/').status_code, 404)
        Article.objects.filter(pk=self.article.pk).update(hidden=True)
        self.assertEqual(self.page().status_code, 404)

    def test_it_shows_the_article_and_links_out_to_it_safely(self):
        response = self.page()
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'news/article.html')
        self.assertContains(response, '<title>Worth discussing | VossieGram</title>', html=False)
        self.assertContains(response, 'A summary.')
        self.assertContains(response, 'href="https://example.com/discuss"')
        self.assertContains(response, 'rel="noopener noreferrer"')

    def test_the_vote_buttons_return_to_the_discussion(self):
        self.assertContains(self.page(), f'name="next" value="{self.url}#article-{self.article.pk}"')

    def test_the_card_does_not_link_to_the_page_you_are_already_on(self):
        self.assertNotContains(self.page(), 'aria-label="Discuss"')

    def test_there_is_a_way_back_and_an_anchor_for_the_comments(self):
        response = self.page()
        self.assertContains(response, 'Back to the news')
        self.assertContains(response, 'id="comments"')

    def test_with_no_comments_it_invites_the_first_one(self):
        response = self.page()
        self.assertContains(response, 'No comments yet')
        self.assertEqual(response.context['comment_count'], 0)

    def test_comments_and_replies_are_shown_with_who_wrote_them(self):
        top = make_comment(self.article, self.bob, 'A first thought')
        make_comment(self.article, self.alice, 'A reply to it', parent=top)
        response = self.page()
        html = response.content.decode()
        self.assertLess(html.index('A first thought'), html.index('A reply to it'))
        self.assertContains(response, 'href="/profile/bob"')
        self.assertEqual(response.context['comment_count'], 2)
        self.assertContains(response, '2 comments')

    def test_the_count_is_singular_for_one_comment(self):
        make_comment(self.article, self.bob, 'Only one')
        self.assertContains(self.page(), '1 comment<')

    def test_comment_text_is_escaped(self):
        make_comment(self.article, self.bob, '<script>alert(1)</script> and <b>bold</b>')
        response = self.page()
        self.assertNotContains(response, '<script>alert(1)</script>')
        self.assertContains(response, '&lt;script&gt;alert(1)&lt;/script&gt;')
        self.assertNotContains(response, '<b>bold</b>')

    def test_a_removed_comment_with_replies_leaves_a_placeholder_and_never_its_text(self):
        for state, label in ((Comment.DELETED, '[deleted]'), (Comment.HIDDEN, '[removed by a moderator]')):
            with self.subTest(state=state):
                Comment.objects.all().delete()
                gone = make_comment(self.article, self.bob, 'secret removed text', state=state)
                make_comment(self.article, self.alice, 'A reply that stays', parent=gone)
                response = self.page()
                self.assertContains(response, label)
                self.assertContains(response, 'A reply that stays')
                self.assertNotContains(response, 'secret removed text')

    def test_removed_comments_without_replies_leave_no_trace(self):
        carol = make_user('carol')
        make_comment(self.article, carol, 'secret removed text', state=Comment.DELETED)
        make_comment(self.article, self.bob, 'visible one')
        response = self.page()
        self.assertNotContains(response, 'secret removed text')
        self.assertNotContains(response, 'carol')
        self.assertEqual(response.context['comment_count'], 1)

    def test_the_number_of_queries_does_not_grow_with_the_number_of_comments(self):
        top = make_comment(self.article, self.bob, 'first')
        make_comment(self.article, self.alice, 'reply', parent=top)

        def count():
            with CaptureQueriesContext(connection) as context:
                self.assertEqual(self.page().status_code, 200)
            return len(context)

        few = count()
        for number in range(25):
            author = make_user(f'writer{number}')
            parent = make_comment(self.article, author, f'comment {number}')
            make_comment(self.article, self.bob, f'reply {number}', parent=parent)
        self.assertEqual(count(), few)


class HomeLinksToDiscussionTests(HomeTestCase):
    def test_every_card_links_to_its_discussion(self):
        article = make_article()
        response = self.get()
        self.assertContains(response, 'aria-label="Discuss"', count=1)
        self.assertContains(response, f'href="/news/{article.pk}/#comments"')
