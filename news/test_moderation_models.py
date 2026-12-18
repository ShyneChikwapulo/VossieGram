from datetime import timedelta

from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from main.tests import make_user
from news.models import ModerationLog, Report
from news.test_comment_models import make_comment
from news.test_home import make_article


def make_report(reporter, comment=None, article=None, reason=Report.SPAM, **overrides):
    return Report.objects.create(reporter=reporter, comment=comment, article=article, reason=reason, **overrides)


class ReportModelTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.carol = make_user('carol')
        self.article = make_article()
        self.comment = make_comment(self.article, self.bob, 'A questionable comment')

    def test_a_new_report_is_open_and_unreviewed(self):
        report = make_report(self.alice, comment=self.comment)
        self.assertEqual(report.status, Report.OPEN)
        self.assertEqual((report.reviewed_by, report.reviewed_at, report.details), (None, None, ''))
        self.assertIsNotNone(report.created_at)

    def test_the_target_and_its_kind(self):
        on_comment = make_report(self.alice, comment=self.comment)
        on_article = make_report(self.alice, article=self.article)
        self.assertEqual((on_comment.target, on_comment.target_kind), (self.comment, 'comment'))
        self.assertEqual((on_article.target, on_article.target_kind), (self.article, 'article'))

    def test_the_reasons_and_statuses(self):
        self.assertEqual({value for value, _ in Report.REASONS}, {'spam', 'abuse', 'off_topic', 'other'})
        self.assertEqual({value for value, _ in Report.STATUSES}, {'open', 'actioned', 'dismissed'})

    def test_exactly_one_target_is_required_by_the_database(self):
        for kwargs in ({}, {'comment': self.comment, 'article': self.article}):
            with self.subTest(kwargs=sorted(kwargs)):
                with self.assertRaises(IntegrityError):
                    with transaction.atomic():
                        make_report(self.alice, **kwargs)

    def test_exactly_one_target_is_also_checked_by_validation(self):
        for kwargs in ({}, {'comment': self.comment, 'article': self.article}):
            with self.subTest(kwargs=sorted(kwargs)):
                with self.assertRaises(ValidationError):
                    Report(reporter=self.alice, reason=Report.SPAM, **kwargs).full_clean()

    def test_an_unknown_reason_or_status_is_not_valid(self):
        for field, value in (('reason', 'nonsense'), ('status', 'archived')):
            with self.subTest(field=field):
                report = Report(reporter=self.alice, comment=self.comment, reason=Report.SPAM)
                setattr(report, field, value)
                with self.assertRaises(ValidationError) as caught:
                    report.full_clean()
                self.assertIn(field, caught.exception.message_dict)

    def test_details_have_a_maximum_length(self):
        report = Report(reporter=self.alice, comment=self.comment, reason=Report.OTHER, details='x' * 300)
        report.full_clean()
        report.details = 'x' * 301
        with self.assertRaises(ValidationError) as caught:
            report.full_clean()
        self.assertIn('details', caught.exception.message_dict)

    def test_a_person_can_report_a_comment_once(self):
        make_report(self.alice, comment=self.comment)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                make_report(self.alice, comment=self.comment, reason=Report.ABUSE)

    def test_a_person_can_report_an_article_once(self):
        make_report(self.alice, article=self.article)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                make_report(self.alice, article=self.article, reason=Report.ABUSE)

    def test_different_people_and_different_targets_are_independent(self):
        other_comment = make_comment(self.article, self.bob, 'another')
        make_report(self.alice, comment=self.comment)
        make_report(self.carol, comment=self.comment)
        make_report(self.alice, comment=other_comment)
        make_report(self.alice, article=self.article)  # the article and its comment are separate targets
        self.assertEqual(Report.objects.count(), 4)

    def test_open_leaves_out_reports_that_were_dealt_with(self):
        open_report = make_report(self.alice, comment=self.comment)
        make_report(self.carol, comment=self.comment, status=Report.ACTIONED)
        make_report(self.bob, article=self.article, status=Report.DISMISSED)
        self.assertEqual(list(Report.objects.open()), [open_report])

    def test_the_newest_report_comes_first(self):
        now = timezone.now()
        older = make_report(self.alice, comment=self.comment, created_at=now - timedelta(hours=1))
        newer = make_report(self.carol, comment=self.comment, created_at=now)
        self.assertEqual(list(Report.objects.all()), [newer, older])

    def test_deleting_the_reported_item_deletes_its_reports(self):
        make_report(self.alice, comment=self.comment)
        make_report(self.alice, article=self.article)
        self.comment.delete()
        self.assertEqual(Report.objects.count(), 1)
        self.article.delete()
        self.assertEqual(Report.objects.count(), 0)

    def test_deleting_an_article_also_deletes_reports_on_its_comments(self):
        make_report(self.alice, comment=self.comment)
        self.article.delete()
        self.assertEqual(Report.objects.count(), 0)

    def test_deleting_a_reporter_deletes_their_reports(self):
        make_report(self.alice, comment=self.comment)
        make_report(self.carol, comment=self.comment)
        self.alice.delete()
        self.assertEqual(list(Report.objects.values_list('reporter__username', flat=True)), ['carol'])

    def test_deleting_a_reviewer_keeps_the_report_but_not_who_reviewed_it(self):
        report = make_report(self.alice, comment=self.comment, status=Report.ACTIONED,
                             reviewed_by=self.carol, reviewed_at=timezone.now())
        self.carol.delete()
        report.refresh_from_db()
        self.assertEqual((report.status, report.reviewed_by), (Report.ACTIONED, None))

    def test_the_moderation_permission_exists(self):
        self.assertTrue(Permission.objects.filter(codename='can_moderate', content_type__app_label='news').exists())


class ModerationLogTests(TestCase):
    def setUp(self):
        self.moderator = make_user('mod')

    def log(self, **overrides):
        values = {
            'moderator': self.moderator, 'action': ModerationLog.HIDE_COMMENT,
            'target_kind': 'comment', 'target_id': 5, 'summary': 'Some removed text', **overrides,
        }
        return ModerationLog.objects.create(**values)

    def test_the_actions(self):
        self.assertEqual(
            {value for value, _ in ModerationLog.ACTIONS},
            {'hide_comment', 'restore_comment', 'hide_article', 'restore_article', 'dismiss'},
        )

    def test_an_entry_says_who_did_what_to_which_item(self):
        entry = self.log()
        self.assertEqual((entry.moderator, entry.target_kind, entry.target_id), (self.moderator, 'comment', 5))
        self.assertIn('mod', str(entry))
        self.assertIsNotNone(entry.created_at)

    def test_the_log_survives_the_moderator_being_deleted(self):
        entry = self.log()
        self.moderator.delete()
        entry.refresh_from_db()
        self.assertIsNone(entry.moderator)
        self.assertIn('deleted', str(entry))

    def test_the_log_survives_the_item_being_deleted(self):
        article = make_article()
        comment = make_comment(article, make_user('bob'), 'Text that will go')
        entry = self.log(target_id=comment.pk, summary=comment.body)
        article.delete()
        entry.refresh_from_db()
        self.assertEqual(entry.summary, 'Text that will go')

    def test_the_newest_entry_comes_first(self):
        now = timezone.now()
        older = self.log(created_at=now - timedelta(hours=1))
        newer = self.log(created_at=now)
        self.assertEqual(list(ModerationLog.objects.all()), [newer, older])

    def test_the_summary_is_optional_but_limited(self):
        self.log(summary='')
        entry = ModerationLog(moderator=self.moderator, action=ModerationLog.DISMISS, target_kind='article',
                              target_id=1, summary='x' * 201)
        with self.assertRaises(ValidationError) as caught:
            entry.full_clean()
        self.assertIn('summary', caught.exception.message_dict)
