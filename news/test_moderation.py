from datetime import timedelta

from django.contrib.auth.models import AnonymousUser, Permission
from django.core.exceptions import PermissionDenied
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from main.tests import make_user
from news import moderation
from news.models import Article, Comment, ModerationLog, Report
from news.test_comment_models import make_comment
from news.test_home import make_article
from news.test_moderation_models import make_report


def make_moderator(username='mod'):
    """A staff user holding the can_moderate permission."""
    user = make_user(username)
    user.is_staff = True
    user.save()
    user.user_permissions.add(Permission.objects.get(codename='can_moderate', content_type__app_label='news'))
    return make_user_fresh(user.pk)


def make_user_fresh(pk):
    from django.contrib.auth.models import User
    return User.objects.get(pk=pk)  # a fresh instance, so no permission cache is carried over


class CanModerateTests(TestCase):
    def test_nobody_signed_out_can(self):
        self.assertFalse(moderation.can_moderate(AnonymousUser()))

    def test_an_ordinary_user_cannot(self):
        self.assertFalse(moderation.can_moderate(make_user('alice')))

    def test_staff_without_the_permission_cannot(self):
        user = make_user('staffer')
        user.is_staff = True
        user.save()
        self.assertFalse(moderation.can_moderate(user))

    def test_a_non_staff_user_with_the_permission_cannot(self):
        user = make_user('alice')
        user.user_permissions.add(Permission.objects.get(codename='can_moderate'))
        self.assertFalse(moderation.can_moderate(make_user_fresh(user.pk)))

    def test_staff_with_the_permission_can(self):
        self.assertTrue(moderation.can_moderate(make_moderator()))

    def test_a_superuser_can(self):
        user = make_user('root')
        user.is_staff = user.is_superuser = True
        user.save()
        self.assertTrue(moderation.can_moderate(make_user_fresh(user.pk)))

    def test_an_inactive_moderator_cannot(self):
        mod = make_moderator()
        mod.is_active = False
        mod.save()
        self.assertFalse(moderation.can_moderate(make_user_fresh(mod.pk)))


class OpenCasesTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.carol = make_user('carol')
        self.article = make_article()
        self.comment = make_comment(self.article, self.bob, 'A questionable comment')
        self.other = make_comment(self.article, self.bob, 'Another comment')

    def test_reports_on_the_same_item_make_one_case(self):
        make_report(self.alice, comment=self.comment, reason=Report.SPAM)
        make_report(self.carol, comment=self.comment, reason=Report.ABUSE)
        (case,) = moderation.open_cases()
        self.assertEqual((case.kind, case.target, case.count), ('comment', self.comment, 2))
        self.assertEqual(case.reasons, [('Abusive or harassing', 1), ('Spam or advertising', 1)])

    def test_comments_and_articles_are_separate_cases(self):
        make_report(self.alice, comment=self.comment)
        make_report(self.alice, article=self.article)
        self.assertEqual({case.kind for case in moderation.open_cases()}, {'comment', 'article'})

    def test_the_most_reported_comes_first_then_the_oldest(self):
        now = timezone.now()
        make_report(self.alice, comment=self.other, created_at=now - timedelta(hours=5))   # one report, older
        make_report(self.alice, comment=self.comment, created_at=now - timedelta(hours=1))  # two reports
        make_report(self.carol, comment=self.comment, created_at=now - timedelta(hours=2))
        make_report(self.alice, article=self.article, created_at=now)                       # one report, newer
        order = [(case.kind, case.target.pk) for case in moderation.open_cases()]
        self.assertEqual(order, [('comment', self.comment.pk), ('comment', self.other.pk), ('article', self.article.pk)])

    def test_dealt_with_reports_are_left_out_and_not_counted(self):
        make_report(self.alice, comment=self.comment)
        make_report(self.carol, comment=self.comment, status=Report.ACTIONED)
        make_report(self.alice, comment=self.other, status=Report.DISMISSED)
        (case,) = moderation.open_cases()
        self.assertEqual((case.target, case.count), (self.comment, 1))

    def test_a_case_lists_its_reports_newest_first_with_who_why_and_note(self):
        now = timezone.now()
        older = make_report(self.alice, comment=self.comment, reason=Report.SPAM, details='Selling things',
                            created_at=now - timedelta(hours=2))
        newer = make_report(self.carol, comment=self.comment, reason=Report.ABUSE, created_at=now)
        (case,) = moderation.open_cases()
        self.assertEqual(case.reports, [newer, older])
        self.assertEqual((case.reports[1].reporter, case.reports[1].details), (self.alice, 'Selling things'))

    def test_a_case_says_whether_the_item_is_already_removed(self):
        deleted = make_comment(self.article, self.bob, 'gone', state=Comment.DELETED)
        hidden_article = make_article(hidden=True)
        for target in (self.comment, deleted):
            make_report(self.alice, comment=target)
        make_report(self.alice, article=hidden_article)
        removed = {(case.kind, case.target.pk): case.removed for case in moderation.open_cases()}
        self.assertEqual(removed, {
            ('comment', self.comment.pk): False, ('comment', deleted.pk): True, ('article', hidden_article.pk): True,
        })

    def test_the_number_of_queries_does_not_grow_with_the_number_of_cases(self):
        make_report(self.alice, comment=self.comment)

        def count():
            with CaptureQueriesContext(connection) as context:
                list(moderation.open_cases())
            return len(context)

        few = count()
        for number in range(6):
            comment = make_comment(make_article(), self.bob, f'comment {number}')
            make_report(self.alice, comment=comment)
            make_report(self.carol, comment=comment)
            make_report(self.alice, article=make_article())
        self.assertEqual(count(), few)


class ActionTests(TestCase):
    def setUp(self):
        self.mod = make_moderator()
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.carol = make_user('carol')
        self.article = make_article(title='A reported article')
        self.comment = make_comment(self.article, self.bob, 'A questionable comment')
        self.other = make_comment(self.article, self.bob, 'Another comment')

    def status(self, report):
        report.refresh_from_db()
        return report.status

    def test_hiding_a_comment_hides_it_closes_its_open_reports_and_logs_it(self):
        first = make_report(self.alice, comment=self.comment)
        second = make_report(self.carol, comment=self.comment)
        elsewhere = make_report(self.alice, comment=self.other)
        moderation.hide(self.mod, 'comment', self.comment.pk)
        self.comment.refresh_from_db()
        self.assertEqual(self.comment.state, Comment.HIDDEN)
        for report in (first, second):
            report.refresh_from_db()
            self.assertEqual((report.status, report.reviewed_by), (Report.ACTIONED, self.mod))
            self.assertIsNotNone(report.reviewed_at)
        self.assertEqual(self.status(elsewhere), Report.OPEN)
        entry = ModerationLog.objects.get()
        self.assertEqual(
            (entry.moderator, entry.action, entry.target_kind, entry.target_id, entry.summary),
            (self.mod, ModerationLog.HIDE_COMMENT, 'comment', self.comment.pk, 'A questionable comment'),
        )

    def test_hiding_an_article_hides_it_and_logs_it_with_its_title(self):
        report = make_report(self.alice, article=self.article)
        moderation.hide(self.mod, 'article', self.article.pk)
        self.article.refresh_from_db()
        self.assertTrue(self.article.hidden)
        self.assertEqual(self.status(report), Report.ACTIONED)
        entry = ModerationLog.objects.get()
        self.assertEqual((entry.action, entry.target_kind, entry.summary), (ModerationLog.HIDE_ARTICLE, 'article', 'A reported article'))

    def test_a_comment_the_author_already_deleted_stays_deleted_but_its_reports_are_closed(self):
        gone = make_comment(self.article, self.bob, 'deleted later', state=Comment.DELETED)
        report = make_report(self.alice, comment=gone)
        moderation.hide(self.mod, 'comment', gone.pk)
        gone.refresh_from_db()
        self.assertEqual(gone.state, Comment.DELETED)
        self.assertEqual(self.status(report), Report.ACTIONED)
        self.assertEqual(ModerationLog.objects.count(), 1)

    def test_something_nobody_reported_can_still_be_hidden(self):
        moderation.hide(self.mod, 'comment', self.other.pk)
        self.other.refresh_from_db()
        self.assertEqual(self.other.state, Comment.HIDDEN)
        self.assertEqual(ModerationLog.objects.get().action, ModerationLog.HIDE_COMMENT)

    def test_the_log_summary_is_cut_to_fit(self):
        long = make_comment(self.article, self.bob, 'x' * 500)
        moderation.hide(self.mod, 'comment', long.pk)
        summary = ModerationLog.objects.get().summary
        self.assertEqual(len(summary), 200)
        self.assertTrue(summary.endswith('…'))

    def test_dismissing_closes_the_reports_and_leaves_the_content_alone(self):
        first = make_report(self.alice, comment=self.comment)
        second = make_report(self.carol, comment=self.comment)
        moderation.dismiss(self.mod, 'comment', self.comment.pk)
        self.comment.refresh_from_db()
        self.assertEqual(self.comment.state, Comment.VISIBLE)
        for report in (first, second):
            report.refresh_from_db()
            self.assertEqual((report.status, report.reviewed_by), (Report.DISMISSED, self.mod))
        entry = ModerationLog.objects.get()
        self.assertEqual(
            (entry.action, entry.target_kind, entry.target_id, entry.summary),
            (ModerationLog.DISMISS, 'comment', self.comment.pk, 'A questionable comment'),
        )

    def test_reports_already_dealt_with_are_not_reopened_or_changed(self):
        earlier = make_report(self.alice, comment=self.comment, status=Report.DISMISSED)
        moderation.hide(self.mod, 'comment', self.comment.pk)
        self.assertEqual(self.status(earlier), Report.DISMISSED)

    def test_only_moderators_can_act_and_nothing_changes_when_they_are_refused(self):
        report = make_report(self.alice, comment=self.comment)
        staff_only = make_user('staffer')
        staff_only.is_staff = True
        staff_only.save()
        for user in (self.bob, staff_only, AnonymousUser()):
            for action in (moderation.hide, moderation.dismiss):
                with self.subTest(user=str(user), action=action.__name__):
                    with self.assertRaises(PermissionDenied):
                        action(user, 'comment', self.comment.pk)
        self.comment.refresh_from_db()
        self.assertEqual(self.comment.state, Comment.VISIBLE)
        self.assertEqual(self.status(report), Report.OPEN)
        self.assertEqual(ModerationLog.objects.count(), 0)

    def test_unknown_kinds_and_targets_are_refused(self):
        with self.assertRaises(ValueError):
            moderation.hide(self.mod, 'user', 1)
        with self.assertRaises(Comment.DoesNotExist):
            moderation.hide(self.mod, 'comment', 999999)
        with self.assertRaises(Article.DoesNotExist):
            moderation.dismiss(self.mod, 'article', 999999)
        self.assertEqual(ModerationLog.objects.count(), 0)
