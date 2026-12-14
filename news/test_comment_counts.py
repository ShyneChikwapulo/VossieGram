from django.db import connection
from django.test.utils import CaptureQueriesContext

from main.tests import make_user
from news import engagement
from news.models import Comment
from news.test_comment_models import make_comment
from news.test_home import HomeTestCase, make_article


class AttachCommentCountTests(HomeTestCase):
    def setUp(self):
        super().setUp()
        self.bob = make_user('bob')

    def counts(self, *articles):
        return [a.comment_count for a in engagement.attach_engagement(self.alice, list(articles))]

    def test_an_article_with_no_comments_has_a_count_of_zero(self):
        self.assertEqual(self.counts(make_article()), [0])

    def test_replies_count_and_removed_comments_do_not(self):
        article = make_article()
        top = make_comment(article, self.bob, 'top')
        make_comment(article, self.alice, 'reply', parent=top)
        make_comment(article, self.bob, 'gone', state=Comment.DELETED)
        make_comment(article, self.bob, 'hidden', state=Comment.HIDDEN)
        self.assertEqual(self.counts(article), [2])

    def test_each_article_gets_its_own_count(self):
        first, second, third = make_article(), make_article(), make_article()
        make_comment(first, self.bob, 'one')
        make_comment(second, self.bob, 'a')
        make_comment(second, self.alice, 'b')
        self.assertEqual(self.counts(first, second, third), [1, 2, 0])

    def test_no_articles_is_fine(self):
        self.assertEqual(engagement.attach_engagement(self.alice, []), [])


class CardCommentCountTests(HomeTestCase):
    def setUp(self):
        super().setUp()
        self.bob = make_user('bob')
        self.article = make_article()

    def test_a_card_without_comments_says_just_discuss(self):
        response = self.get()
        self.assertContains(response, 'aria-label="Discuss"', count=1)
        self.assertNotContains(response, 'data-comment-count')

    def test_one_comment_is_singular(self):
        make_comment(self.article, self.bob, 'only one')
        response = self.get()
        self.assertContains(response, 'aria-label="Discuss (1 comment)"')
        self.assertRegex(response.content.decode(), r'data-comment-count>\s*1\s*<')

    def test_several_comments_are_plural(self):
        for number in range(3):
            make_comment(self.article, self.bob, f'comment {number}')
        response = self.get()
        self.assertContains(response, 'aria-label="Discuss (3 comments)"')
        self.assertRegex(response.content.decode(), r'data-comment-count>\s*3\s*<')

    def test_removed_comments_are_not_counted_on_the_card(self):
        make_comment(self.article, self.bob, 'gone', state=Comment.DELETED)
        self.assertNotContains(self.get(), 'data-comment-count')

    def test_the_saved_page_shows_counts_too(self):
        from news.models import Bookmark
        Bookmark.objects.create(user=self.alice, article=self.article)
        make_comment(self.article, self.bob, 'a comment')
        self.assertContains(self.client.get('/saved/'), 'aria-label="Discuss (1 comment)"')

    def test_the_number_of_queries_does_not_grow_with_the_comments(self):
        def count():
            with CaptureQueriesContext(connection) as context:
                self.assertEqual(self.get().status_code, 200)
            return len(context)

        make_comment(self.article, self.bob, 'first')
        few = count()
        for number in range(6):
            article = make_article()
            for comment in range(4):
                make_comment(article, self.bob, f'comment {comment}')
        self.assertEqual(count(), few)
