from django.core.cache import cache
from django.test import Client
from django.urls import reverse

from main.tests import make_user
from news.models import Article, Comment, Report
from news.test_comment_models import make_comment
from news.test_home import HomeTestCase, make_article


class ReportViewTests(HomeTestCase):
    def setUp(self):
        cache.clear()
        super().setUp()
        self.bob = make_user('bob')
        self.article = make_article(title='Worth reporting')
        self.page_url = f'/news/{self.article.pk}/'
        self.comment = make_comment(self.article, self.bob, 'A questionable comment')
        self.comment_url = f'/news/comments/{self.comment.pk}/report'
        self.article_url = f'/news/{self.article.pk}/report'

    def report_comment(self, reason='spam', details='', **extra):
        return self.client.post(self.comment_url, {'reason': reason, 'details': details}, **extra)

    def report_article(self, reason='spam', details='', **extra):
        return self.client.post(self.article_url, {'reason': reason, 'details': details}, **extra)

    def test_the_addresses(self):
        self.assertEqual(reverse('comment-report', args=[5]), '/news/comments/5/report')
        self.assertEqual(reverse('article-report', args=[5]), '/news/5/report')

    def test_they_need_a_signed_in_user(self):
        self.client.logout()
        for url in (self.comment_url, self.article_url):
            with self.subTest(url=url):
                response = self.client.post(url, {'reason': 'spam'})
                self.assertEqual(response.status_code, 302)
                self.assertIn('/login-or-register', response['Location'])
        self.assertEqual(Report.objects.count(), 0)

    def test_only_post_is_allowed(self):
        for url in (self.comment_url, self.article_url):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 405)

    def test_they_check_the_csrf_token(self):
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.alice)
        for url in (self.comment_url, self.article_url):
            with self.subTest(url=url):
                self.assertEqual(strict.post(url, {'reason': 'spam'}).status_code, 403)
        self.assertEqual(Report.objects.count(), 0)

    def test_reporting_a_comment_records_it_and_returns_to_it_with_thanks(self):
        response = self.report_comment('abuse', 'Rude to a classmate', follow=True)
        report = Report.objects.get()
        self.assertEqual((report.reporter, report.comment, report.reason, report.details),
                         (self.alice, self.comment, 'abuse', 'Rude to a classmate'))
        self.assertContains(response, 'Thanks. A moderator will take a look.')

    def test_the_redirect_goes_to_the_reported_comment(self):
        response = self.report_comment()
        self.assertRedirects(response, f'{self.page_url}#comment-{self.comment.pk}', fetch_redirect_response=False)

    def test_reporting_an_article_records_it_and_returns_to_it_with_thanks(self):
        response = self.report_article('off_topic', follow=True)
        report = Report.objects.get()
        self.assertEqual((report.reporter, report.article, report.reason), (self.alice, self.article, 'off_topic'))
        self.assertContains(response, 'Thanks. A moderator will take a look.')
        self.assertEqual(response.redirect_chain[0][0], self.page_url)

    def test_a_problem_comes_back_as_a_message_and_records_nothing(self):
        for label, response, message in (
            ('no reason', self.report_comment(reason='', follow=True), 'Choose a reason for the report.'),
            ('bad reason', self.report_comment(reason='nonsense', follow=True), 'Choose a reason for the report.'),
            ('long note', self.report_comment(details='x' * 301, follow=True), 'at most 300 characters'),
        ):
            with self.subTest(label=label):
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, message)
        self.assertEqual(Report.objects.count(), 0)

    def test_you_cannot_report_your_own_comment_and_are_told_so(self):
        mine = make_comment(self.article, self.alice, 'my words')
        response = self.client.post(f'/news/comments/{mine.pk}/report', {'reason': 'spam'}, follow=True)
        self.assertContains(response, 'You cannot report your own comment.')
        self.assertEqual(Report.objects.count(), 0)

    def test_a_repeat_report_is_politely_refused(self):
        self.report_comment()
        response = self.report_comment(follow=True)
        self.assertContains(response, 'You have already reported this.')
        self.assertEqual(Report.objects.count(), 1)

    def test_unknown_removed_and_hidden_targets_are_not_found(self):
        deleted = make_comment(self.article, self.bob, 'gone', state=Comment.DELETED)
        hidden_comment = make_comment(self.article, self.bob, 'hidden', state=Comment.HIDDEN)
        for url in (
            '/news/comments/999999/report', f'/news/comments/{deleted.pk}/report',
            f'/news/comments/{hidden_comment.pk}/report', '/news/999999/report',
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url, {'reason': 'spam'}).status_code, 404)
        Article.objects.filter(pk=self.article.pk).update(hidden=True)
        self.assertEqual(self.report_comment().status_code, 404)
        self.assertEqual(self.report_article().status_code, 404)
        self.assertEqual(Report.objects.count(), 0)


class ReportControlTests(HomeTestCase):
    def setUp(self):
        super().setUp()
        self.bob = make_user('bob')
        self.article = make_article()
        self.mine = make_comment(self.article, self.alice, 'my own words')
        self.theirs = make_comment(self.article, self.bob, 'bobs words')
        self.reply = make_comment(self.article, self.bob, 'bobs reply', parent=self.mine)

    def html(self):
        return self.client.get(f'/news/{self.article.pk}/').content.decode()

    def test_other_peoples_comments_and_replies_have_a_report_form_and_yours_do_not(self):
        html = self.html()
        self.assertIn(f'action="/news/comments/{self.theirs.pk}/report"', html)
        self.assertIn(f'action="/news/comments/{self.reply.pk}/report"', html)
        self.assertNotIn(f'action="/news/comments/{self.mine.pk}/report"', html)

    def test_the_form_offers_every_reason_a_note_and_a_csrf_token(self):
        html = self.html()
        for reason in ('spam', 'abuse', 'off_topic', 'other'):
            self.assertIn(f'<option value="{reason}"', html)
        self.assertIn('maxlength="300"', html)
        self.assertRegex(
            html,
            rf'action="/news/comments/{self.theirs.pk}/report" method="post"[^>]*>\s*<input type="hidden" name="csrfmiddlewaretoken"',
        )

    def test_a_comment_you_reported_shows_as_reported_instead_of_a_form(self):
        Report.objects.create(reporter=self.alice, comment=self.theirs, reason=Report.SPAM)
        html = self.html()
        self.assertNotIn(f'action="/news/comments/{self.theirs.pk}/report"', html)
        self.assertEqual(html.count('data-reported'), 1)
        self.assertIn(f'action="/news/comments/{self.reply.pk}/report"', html)

    def test_other_peoples_reports_do_not_show_as_yours(self):
        Report.objects.create(reporter=self.bob, comment=self.mine, reason=Report.SPAM)
        self.assertNotIn('data-reported', self.html())

    def test_removed_comments_offer_no_report(self):
        gone = make_comment(self.article, self.bob, 'secret removed text', state=Comment.DELETED)
        make_comment(self.article, self.alice, 'a reply that stays', parent=gone)
        self.assertNotIn(f'action="/news/comments/{gone.pk}/report"', self.html())

    def test_the_article_has_a_report_form_until_you_have_reported_it(self):
        html = self.html()
        self.assertIn(f'action="/news/{self.article.pk}/report"', html)
        self.assertNotIn('data-article-reported', html)
        Report.objects.create(reporter=self.alice, article=self.article, reason=Report.SPAM)
        html = self.html()
        self.assertNotIn(f'action="/news/{self.article.pk}/report"', html)
        self.assertIn('data-article-reported', html)
