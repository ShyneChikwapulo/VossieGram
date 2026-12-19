"""Reporting comments and articles to moderators. Every rule about who may report what lives here."""
from django.db import IntegrityError, transaction

from .models import Article, Comment, Report

ALREADY_REPORTED = 'You have already reported this.'


class ReportError(Exception):
    """The report cannot be made; the message says why, in words a reader can act on."""


def _already_reported(reporter, comment=None, article=None):
    return Report.objects.filter(reporter=reporter, comment=comment, article=article).exists()


def _checked(reason, details):
    """The reason and the trimmed note, or a ReportError saying what is wrong."""
    if reason not in {value for value, _ in Report.REASONS}:
        raise ReportError('Choose a reason for the report.')
    details = (details or '').strip()
    if len(details) > Report.DETAILS_LENGTH:
        raise ReportError(f'Notes can be at most {Report.DETAILS_LENGTH} characters.')
    return reason, details


def _create(reporter, reason, details, **target):
    if _already_reported(reporter, **target):
        raise ReportError(ALREADY_REPORTED)
    try:
        with transaction.atomic():
            return Report.objects.create(reporter=reporter, reason=reason, details=details, **target)
    except IntegrityError:
        # Two reports raced; the database kept one, and the person is told what is true.
        raise ReportError(ALREADY_REPORTED)


def report_comment(user, comment_id, reason, details=None):
    """Report a visible comment on a visible article. Raises Comment.DoesNotExist for anything else,
    so a report never reveals a comment the person could not see, and ReportError otherwise."""
    comment = Comment.objects.visible().filter(article__hidden=False).get(pk=comment_id)
    reason, details = _checked(reason, details)
    if comment.author_id == user.pk:
        raise ReportError('You cannot report your own comment.')
    return _create(user, reason, details, comment=comment)


def report_article(user, article_id, reason, details=None):
    """Report a visible article. Raises Article.DoesNotExist for a hidden or unknown one."""
    article = Article.objects.visible().get(pk=article_id)
    reason, details = _checked(reason, details)
    return _create(user, reason, details, article=article)
