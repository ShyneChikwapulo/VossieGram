from django.core.cache import cache
from django.db import connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from main.context_processors import navigation
from main.test_navigation import request_for
from main.tests import make_user
from news.models import Comment, ModerationLog, Report
from news.test_comment_models import make_comment
from news.test_home import make_article
from news.test_moderation import make_moderator
from news.test_moderation_models import make_report


class ModerationTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.mod = make_moderator()
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.carol = make_user('carol')
        self.article = make_article(title='A reported article')
        self.comment = make_comment(self.article, self.bob, 'A questionable comment')
        self.client.force_login(self.mod)


class QueueAccessTests(ModerationTestCase):
    def test_the_addresses(self):
        self.assertEqual(reverse('moderation'), '/moderation/')
        self.assertEqual(reverse('moderation-hide', args=['comment', 5]), '/moderation/comment/5/hide')
        self.assertEqual(reverse('moderation-dismiss', args=['article', 5]), '/moderation/article/5/dismiss')

    def test_signed_out_visitors_are_sent_to_sign_in(self):
        self.client.logout()
        response = self.client.get('/moderation/')
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login-or-register', response['Location'])

    def test_everyone_who_is_not_a_moderator_gets_a_plain_not_found(self):
        staff_only = make_user('staffer')
        staff_only.is_staff = True
        staff_only.save()
        urls = ['/moderation/', f'/moderation/comment/{self.comment.pk}/hide', f'/moderation/comment/{self.comment.pk}/dismiss']
        for user in (self.alice, staff_only):
            self.client.force_login(user)
            for url in urls:
                with self.subTest(user=user.username, url=url):
                    response = self.client.get(url) if url == '/moderation/' else self.client.post(url)
                    self.assertEqual(response.status_code, 404)
        self.assertEqual(ModerationLog.objects.count(), 0)

    def test_a_get_does_not_reveal_the_action_addresses_to_non_moderators(self):
        self.client.force_login(self.alice)
        for action in ('hide', 'dismiss'):
            with self.subTest(action=action):
                response = self.client.get(f'/moderation/comment/{self.comment.pk}/{action}')
                self.assertEqual(response.status_code, 404)

    def test_a_moderator_sees_the_queue(self):
        response = self.client.get('/moderation/')
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'news/moderation.html')


class QueueContentTests(ModerationTestCase):
    def test_an_empty_queue_says_so(self):
        self.assertContains(self.client.get('/moderation/'), 'No open reports')

    def test_a_case_shows_the_text_who_reported_it_why_and_how_often(self):
        make_report(self.alice, comment=self.comment, reason=Report.SPAM, details='Selling things')
        make_report(self.carol, comment=self.comment, reason=Report.ABUSE)
        response = self.client.get('/moderation/')
        self.assertContains(response, 'A questionable comment')
        self.assertContains(response, 'href="/profile/bob"')
        self.assertContains(response, 'alice')
        self.assertContains(response, 'carol')
        self.assertContains(response, 'Spam or advertising')
        self.assertContains(response, 'Abusive or harassing')
        self.assertContains(response, 'Selling things')
        self.assertContains(response, '2 reports')

    def test_an_article_case_shows_its_title_and_a_safe_link_to_it(self):
        article = make_article(title='A dubious link', url='https://example.com/dubious')
        make_report(self.alice, article=article, reason=Report.SPAM)
        response = self.client.get('/moderation/')
        self.assertContains(response, 'A dubious link')
        self.assertContains(response, 'href="https://example.com/dubious"')
        self.assertContains(response, '1 report<')

    def test_text_is_escaped(self):
        bad = make_comment(self.article, self.bob, '<script>alert(1)</script>')
        make_report(self.alice, comment=bad, details='<b>note</b>')
        response = self.client.get('/moderation/')
        self.assertNotContains(response, '<script>alert(1)</script>')
        self.assertContains(response, '&lt;script&gt;alert(1)&lt;/script&gt;')
        self.assertNotContains(response, '<b>note</b>')

    def test_a_comment_removed_since_it_was_reported_is_still_shown_to_moderators_with_a_note(self):
        gone = make_comment(self.article, self.bob, 'secret removed text', state=Comment.DELETED)
        make_report(self.alice, comment=gone)
        response = self.client.get('/moderation/')
        self.assertContains(response, 'secret removed text')
        self.assertContains(response, 'Already removed')

    def test_each_case_has_hide_and_dismiss_forms_with_csrf_tokens(self):
        make_report(self.alice, comment=self.comment)
        html = self.client.get('/moderation/').content.decode()
        for action in ('hide', 'dismiss'):
            self.assertRegex(
                html,
                rf'action="/moderation/comment/{self.comment.pk}/{action}" method="post"[^>]*>\s*<input type="hidden" name="csrfmiddlewaretoken"',
            )

    def test_the_number_of_queries_does_not_grow_with_the_number_of_cases(self):
        make_report(self.alice, comment=self.comment)

        def count():
            with CaptureQueriesContext(connection) as context:
                self.assertEqual(self.client.get('/moderation/').status_code, 200)
            return len(context)

        few = count()
        for number in range(6):
            comment = make_comment(make_article(), self.bob, f'comment {number}')
            make_report(self.alice, comment=comment)
            make_report(self.carol, comment=comment)
            make_report(self.alice, article=make_article())
        self.assertEqual(count(), few)


class QueueActionTests(ModerationTestCase):
    def test_hiding_a_comment_goes_back_to_the_queue_with_a_message_and_removes_it_from_view(self):
        report = make_report(self.alice, comment=self.comment)
        response = self.client.post(f'/moderation/comment/{self.comment.pk}/hide', follow=True)
        self.assertEqual(response.redirect_chain[0][0], '/moderation/')
        self.assertContains(response, 'The comment is hidden.')
        self.assertNotContains(response, 'A questionable comment')  # no longer in the queue
        self.comment.refresh_from_db()
        report.refresh_from_db()
        self.assertEqual((self.comment.state, report.status), (Comment.HIDDEN, Report.ACTIONED))
        self.client.force_login(self.alice)
        page = self.client.get(f'/news/{self.article.pk}/')
        self.assertNotContains(page, 'A questionable comment')

    def test_hiding_an_article_makes_it_disappear_from_home(self):
        make_report(self.alice, article=self.article)
        response = self.client.post(f'/moderation/article/{self.article.pk}/hide', follow=True)
        self.assertContains(response, 'The article is hidden.')
        self.assertEqual(self.client.get(f'/news/{self.article.pk}/').status_code, 404)

    def test_dismissing_leaves_the_content_and_says_so(self):
        report = make_report(self.alice, comment=self.comment)
        response = self.client.post(f'/moderation/comment/{self.comment.pk}/dismiss', follow=True)
        self.assertContains(response, 'Reports dismissed.')
        self.comment.refresh_from_db()
        report.refresh_from_db()
        self.assertEqual((self.comment.state, report.status), (Comment.VISIBLE, Report.DISMISSED))

    def test_only_post_is_allowed_and_the_csrf_token_is_checked(self):
        for action in ('hide', 'dismiss'):
            self.assertEqual(self.client.get(f'/moderation/comment/{self.comment.pk}/{action}').status_code, 405)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.mod)
        self.assertEqual(strict.post(f'/moderation/comment/{self.comment.pk}/hide').status_code, 403)
        self.assertEqual(ModerationLog.objects.count(), 0)

    def test_unknown_kinds_and_items_are_not_found(self):
        for url in ('/moderation/user/1/hide', '/moderation/comment/999999/hide', '/moderation/article/999999/dismiss'):
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url).status_code, 404)


class ModerationNavTests(TestCase):
    def labels(self, user, path='/'):
        return [item['label'] for item in navigation(request_for(path, user))['nav_personal']]

    def test_moderators_get_a_moderation_item_that_is_active_on_the_queue(self):
        mod = make_moderator()
        self.assertIn('Moderation', self.labels(mod))
        items = navigation(request_for('/moderation/', mod))['nav_personal']
        self.assertEqual([item['label'] for item in items if item['active']], ['Moderation'])

    def test_nobody_else_sees_it(self):
        staff_only = make_user('staffer')
        staff_only.is_staff = True
        staff_only.save()
        for user in (make_user('alice'), staff_only):
            self.assertNotIn('Moderation', self.labels(user))
