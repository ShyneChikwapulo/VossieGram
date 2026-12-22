from datetime import timedelta

from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from main.context_processors import navigation
from main.test_navigation import request_for
from main.tests import make_user
from news import moderation
from news.models import Article, Comment, ModerationLog, Report
from news.test_comment_models import make_comment
from news.test_home import make_article
from news.test_moderation_models import make_report
from news.test_moderation_views import ModerationTestCase


def make_entry(moderator, **overrides):
    values = {
        'moderator': moderator, 'action': ModerationLog.DISMISS,
        'target_kind': 'comment', 'target_id': 1, 'summary': 'Some text', **overrides,
    }
    return ModerationLog.objects.create(**values)


class RestoreTests(ModerationTestCase):
    def test_restoring_a_hidden_comment_shows_it_again_and_logs_it(self):
        moderation.hide(self.mod, 'comment', self.comment.pk)
        self.assertTrue(moderation.restore(self.mod, 'comment', self.comment.pk))
        self.comment.refresh_from_db()
        self.assertEqual(self.comment.state, Comment.VISIBLE)
        entry = ModerationLog.objects.first()
        self.assertEqual(
            (entry.moderator, entry.action, entry.target_id, entry.summary),
            (self.mod, ModerationLog.RESTORE_COMMENT, self.comment.pk, 'A questionable comment'),
        )

    def test_restoring_a_hidden_article_shows_it_again_and_logs_it(self):
        moderation.hide(self.mod, 'article', self.article.pk)
        self.assertTrue(moderation.restore(self.mod, 'article', self.article.pk))
        self.article.refresh_from_db()
        self.assertFalse(self.article.hidden)
        self.assertEqual(ModerationLog.objects.first().action, ModerationLog.RESTORE_ARTICLE)

    def test_a_comment_its_author_deleted_is_never_brought_back(self):
        gone = make_comment(self.article, self.bob, 'gone', state=Comment.DELETED)
        self.assertFalse(moderation.restore(self.mod, 'comment', gone.pk))
        gone.refresh_from_db()
        self.assertEqual(gone.state, Comment.DELETED)
        self.assertEqual(ModerationLog.objects.count(), 0)

    def test_restoring_something_that_is_not_hidden_changes_and_logs_nothing(self):
        self.assertFalse(moderation.restore(self.mod, 'comment', self.comment.pk))
        self.assertFalse(moderation.restore(self.mod, 'article', self.article.pk))
        self.assertEqual(ModerationLog.objects.count(), 0)

    def test_restoring_does_not_reopen_reports(self):
        report = make_report(self.alice, comment=self.comment)
        moderation.hide(self.mod, 'comment', self.comment.pk)
        moderation.restore(self.mod, 'comment', self.comment.pk)
        report.refresh_from_db()
        self.assertEqual(report.status, Report.ACTIONED)

    def test_only_moderators_can_restore(self):
        moderation.hide(self.mod, 'comment', self.comment.pk)
        with self.assertRaises(moderation.PermissionDenied):
            moderation.restore(self.bob, 'comment', self.comment.pk)
        self.comment.refresh_from_db()
        self.assertEqual(self.comment.state, Comment.HIDDEN)

    def test_unknown_kinds_and_targets_are_refused(self):
        with self.assertRaises(ValueError):
            moderation.restore(self.mod, 'user', 1)
        with self.assertRaises(Article.DoesNotExist):
            moderation.restore(self.mod, 'article', 999999)


class LogAccessTests(ModerationTestCase):
    def test_the_addresses(self):
        self.assertEqual(reverse('moderation-log'), '/moderation/log/')
        self.assertEqual(reverse('moderation-restore', args=['comment', 5]), '/moderation/comment/5/restore')

    def test_signed_out_visitors_are_sent_to_sign_in(self):
        self.client.logout()
        response = self.client.get('/moderation/log/')
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login-or-register', response['Location'])

    def test_non_moderators_get_a_plain_not_found(self):
        self.client.force_login(self.alice)
        url = f'/moderation/comment/{self.comment.pk}/restore'
        self.assertEqual(self.client.get('/moderation/log/').status_code, 404)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url).status_code, 404)


class LogContentTests(ModerationTestCase):
    def log_page(self, query=''):
        response = self.client.get(f'/moderation/log/{query}')
        self.assertEqual(response.status_code, 200)
        return response

    def test_an_empty_log_says_so(self):
        self.assertContains(self.log_page(), 'Nothing has been done yet')

    def test_entries_show_who_did_what_newest_first(self):
        now = timezone.now()
        make_entry(self.mod, summary='older entry', created_at=now - timedelta(hours=1))
        make_entry(self.mod, summary='newer entry', created_at=now)
        response = self.log_page()
        self.assertContains(response, 'Dismissed reports')
        self.assertContains(response, self.mod.username)
        html = response.content.decode()
        self.assertLess(html.index('newer entry'), html.index('older entry'))

    def test_an_entry_by_a_deleted_account_is_still_shown(self):
        make_entry(None)
        self.assertContains(self.log_page(), 'a deleted account')

    def test_summaries_are_escaped(self):
        make_entry(self.mod, summary='<script>alert(1)</script>')
        response = self.log_page()
        self.assertNotContains(response, '<script>alert(1)</script>')
        self.assertContains(response, '&lt;script&gt;')

    def test_restore_is_offered_only_while_the_item_is_hidden(self):
        action = f'action="/moderation/comment/{self.comment.pk}/restore"'
        moderation.hide(self.mod, 'comment', self.comment.pk)
        self.assertContains(self.log_page(), action)
        moderation.restore(self.mod, 'comment', self.comment.pk)
        self.assertNotContains(self.log_page(), action)

    def test_an_item_that_no_longer_exists_keeps_its_entry_without_a_button(self):
        moderation.hide(self.mod, 'article', self.article.pk)
        self.article.delete()
        response = self.log_page()
        self.assertContains(response, 'A reported article')
        self.assertNotContains(response, '/restore"')

    def test_the_log_is_paginated(self):
        for number in range(21):
            make_entry(self.mod, summary=f'entry {number}')
        self.assertEqual(len(self.log_page().context['page']), 20)
        self.assertEqual(len(self.log_page('?page=2').context['page']), 1)

    def test_the_number_of_queries_does_not_grow_with_the_number_of_entries(self):
        moderation.hide(self.mod, 'comment', self.comment.pk)
        moderation.hide(self.mod, 'article', make_article().pk)

        def count():
            with CaptureQueriesContext(connection) as context:
                self.log_page()
            return len(context)

        few = count()
        for number in range(5):
            moderation.hide(self.mod, 'comment', make_comment(make_article(), self.bob, f'c{number}').pk)
            moderation.hide(self.mod, 'article', make_article().pk)
        self.assertEqual(count(), few)

    def test_the_queue_links_to_the_log(self):
        self.assertContains(self.client.get('/moderation/'), 'href="/moderation/log/"')


class RestoreViewTests(ModerationTestCase):
    def test_restoring_a_comment_goes_back_to_the_log_with_a_message(self):
        moderation.hide(self.mod, 'comment', self.comment.pk)
        response = self.client.post(f'/moderation/comment/{self.comment.pk}/restore', follow=True)
        self.assertEqual(response.redirect_chain[0][0], '/moderation/log/')
        self.assertContains(response, 'The comment is restored.')
        self.assertContains(self.client.get(f'/news/{self.article.pk}/'), 'A questionable comment')

    def test_restoring_an_article_brings_its_page_back(self):
        moderation.hide(self.mod, 'article', self.article.pk)
        response = self.client.post(f'/moderation/article/{self.article.pk}/restore', follow=True)
        self.assertContains(response, 'The article is restored.')
        self.assertEqual(self.client.get(f'/news/{self.article.pk}/').status_code, 200)

    def test_restoring_nothing_says_so(self):
        response = self.client.post(f'/moderation/comment/{self.comment.pk}/restore', follow=True)
        self.assertContains(response, 'There was nothing to restore.')

    def test_only_post_is_allowed_and_the_csrf_token_is_checked(self):
        url = f'/moderation/comment/{self.comment.pk}/restore'
        self.assertEqual(self.client.get(url).status_code, 405)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.mod)
        self.assertEqual(strict.post(url).status_code, 403)

    def test_unknown_kinds_and_items_are_not_found(self):
        for url in ('/moderation/user/1/restore', '/moderation/comment/999999/restore'):
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url).status_code, 404)


class LogNavTests(ModerationTestCase):
    def test_the_moderation_item_stays_active_on_the_log(self):
        items = navigation(request_for('/moderation/log/', self.mod))['nav_personal']
        self.assertEqual([item['label'] for item in items if item['active']], ['Moderation'])
