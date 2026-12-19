from unittest import mock

from django.test import TestCase

from main.tests import make_user
from news import reporting
from news.models import Article, Comment, Report
from news.test_comment_models import make_comment
from news.test_home import make_article


class ReportServiceTests(TestCase):
    def setUp(self):
        self.alice = make_user('alice')
        self.bob = make_user('bob')
        self.article = make_article()
        self.comment = make_comment(self.article, self.bob, 'A questionable comment')

    def refused(self, call, *args, **kwargs):
        with self.assertRaises(reporting.ReportError) as caught:
            call(*args, **kwargs)
        return str(caught.exception)

    def test_a_comment_report_records_who_what_and_why(self):
        report = reporting.report_comment(self.alice, self.comment.pk, Report.SPAM, '  Selling things \n')
        self.assertEqual(
            (report.reporter, report.comment, report.article, report.reason, report.details, report.status),
            (self.alice, self.comment, None, Report.SPAM, 'Selling things', Report.OPEN),
        )

    def test_an_article_report_records_who_what_and_why(self):
        report = reporting.report_article(self.alice, self.article.pk, Report.OFF_TOPIC)
        self.assertEqual(
            (report.reporter, report.article, report.comment, report.reason, report.details),
            (self.alice, self.article, None, Report.OFF_TOPIC, ''),
        )

    def test_the_note_is_optional_and_limited(self):
        reporting.report_comment(self.alice, self.comment.pk, Report.OTHER, None)
        other = make_comment(self.article, self.bob, 'another')
        reporting.report_comment(self.alice, other.pk, Report.OTHER, 'x' * Report.DETAILS_LENGTH)
        third = make_comment(self.article, self.bob, 'third')
        self.assertIn('300', self.refused(
            reporting.report_comment, self.alice, third.pk, Report.OTHER, 'x' * (Report.DETAILS_LENGTH + 1),
        ))
        self.assertEqual(Report.objects.count(), 2)

    def test_the_reason_must_be_one_of_the_choices(self):
        for reason in ('', None, 'nonsense', 'SPAM'):
            with self.subTest(reason=reason):
                self.assertIn('reason', self.refused(reporting.report_comment, self.alice, self.comment.pk, reason))
        self.assertEqual(Report.objects.count(), 0)

    def test_you_cannot_report_your_own_comment(self):
        mine = make_comment(self.article, self.alice, 'my words')
        self.assertIn('own comment', self.refused(reporting.report_comment, self.alice, mine.pk, Report.SPAM))
        self.assertEqual(Report.objects.count(), 0)

    def test_you_can_report_something_once(self):
        reporting.report_comment(self.alice, self.comment.pk, Report.SPAM)
        self.assertIn('already reported', self.refused(reporting.report_comment, self.alice, self.comment.pk, Report.ABUSE))
        reporting.report_article(self.alice, self.article.pk, Report.SPAM)
        self.assertIn('already reported', self.refused(reporting.report_article, self.alice, self.article.pk, Report.ABUSE))
        self.assertEqual(Report.objects.count(), 2)

    def test_other_people_can_report_the_same_thing(self):
        reporting.report_comment(self.alice, self.comment.pk, Report.SPAM)
        reporting.report_comment(make_user('carol'), self.comment.pk, Report.ABUSE)
        self.assertEqual(Report.objects.count(), 2)

    def test_two_reports_racing_leave_one_and_a_polite_refusal(self):
        reporting.report_comment(self.alice, self.comment.pk, Report.SPAM)
        # The first look at the existing reports misses the one another request has just made.
        with mock.patch.object(reporting, '_already_reported', return_value=False):
            message = self.refused(reporting.report_comment, self.alice, self.comment.pk, Report.SPAM)
        self.assertIn('already reported', message)
        self.assertEqual(Report.objects.count(), 1)

    def test_comments_that_cannot_be_reported_look_like_they_do_not_exist(self):
        deleted = make_comment(self.article, self.bob, 'gone', state=Comment.DELETED)
        hidden = make_comment(self.article, self.bob, 'hidden', state=Comment.HIDDEN)
        on_hidden_article = make_comment(make_article(hidden=True), self.bob, 'unreachable')
        for pk in (deleted.pk, hidden.pk, on_hidden_article.pk, 999999):
            with self.subTest(pk=pk):
                with self.assertRaises(Comment.DoesNotExist):
                    reporting.report_comment(self.alice, pk, Report.SPAM)
        self.assertEqual(Report.objects.count(), 0)

    def test_articles_that_cannot_be_reported_look_like_they_do_not_exist(self):
        hidden = make_article(hidden=True)
        for pk in (hidden.pk, 999999):
            with self.subTest(pk=pk):
                with self.assertRaises(Article.DoesNotExist):
                    reporting.report_article(self.alice, pk, Report.SPAM)
        self.assertEqual(Report.objects.count(), 0)
