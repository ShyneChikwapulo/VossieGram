"""The moderation queue: who may moderate, what is waiting, and what a moderator can do about it."""
from collections import Counter

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone
from django.utils.text import Truncator

from .models import Article, Comment, ModerationLog, Report

PERMISSION = 'news.can_moderate'
SUMMARY_LENGTH = ModerationLog._meta.get_field('summary').max_length
TARGETS = {'comment': Comment, 'article': Article}


def can_moderate(user):
    # is_staff is checked first, so ordinary users' pages never pay for a permission query.
    return bool(user.is_active and user.is_staff and user.has_perm(PERMISSION))


class Case:
    """Every open report about one comment or article, newest first."""

    def __init__(self, kind, target):
        self.kind = kind
        self.target = target
        self.reports = []

    @property
    def count(self):
        return len(self.reports)

    @property
    def reasons(self):
        tally = Counter(report.get_reason_display() for report in self.reports)
        return sorted(tally.items(), key=lambda item: (-item[1], item[0]))

    @property
    def removed(self):
        if self.kind == 'article':
            return self.target.hidden
        return self.target.state != Comment.VISIBLE


def open_cases():
    """Open reports grouped by what they are about: most reported first, then longest waiting."""
    reports = (
        Report.objects.open()
        .select_related('reporter', 'article', 'comment__author', 'comment__article')
        .order_by('-created_at', '-id')
    )
    cases = {}
    for report in reports:
        key = (report.target_kind, report.comment_id or report.article_id)
        if key not in cases:
            cases[key] = Case(report.target_kind, report.target)
        cases[key].reports.append(report)
    return sorted(cases.values(), key=lambda case: (-case.count, case.reports[-1].created_at))


def _target(user, kind, pk):
    if not can_moderate(user):
        raise PermissionDenied
    if kind not in TARGETS:
        raise ValueError(f'Unknown kind: {kind}')
    return TARGETS[kind].objects.select_for_update().get(pk=pk)


def _close(user, kind, target, status):
    Report.objects.open().filter(**{kind: target}).update(
        status=status, reviewed_by=user, reviewed_at=timezone.now(),
    )


def _log(user, action, kind, target):
    text = target.body if kind == 'comment' else target.title
    ModerationLog.objects.create(
        moderator=user, action=action, target_kind=kind, target_id=target.pk,
        summary=Truncator(text).chars(SUMMARY_LENGTH),
    )


@transaction.atomic
def hide(user, kind, pk):
    """Take a comment or article out of view and close the open reports about it."""
    target = _target(user, kind, pk)
    if kind == 'article':
        target.hidden = True
        target.save(update_fields=['hidden'])
        action = ModerationLog.HIDE_ARTICLE
    else:
        # A comment its author already deleted stays deleted.
        if target.state == Comment.VISIBLE:
            target.state = Comment.HIDDEN
            target.save(update_fields=['state'])
        action = ModerationLog.HIDE_COMMENT
    _close(user, kind, target, Report.ACTIONED)
    _log(user, action, kind, target)


@transaction.atomic
def dismiss(user, kind, pk):
    """Close the open reports and leave the content as it is."""
    target = _target(user, kind, pk)
    _close(user, kind, target, Report.DISMISSED)
    _log(user, ModerationLog.DISMISS, kind, target)


@transaction.atomic
def restore(user, kind, pk):
    """Bring back something a moderator hid. Returns False if there was nothing to restore.

    Only hidden items qualify, so a comment its author deleted never comes back, and reports
    that were already dealt with stay closed.
    """
    target = _target(user, kind, pk)
    if kind == 'article':
        if not target.hidden:
            return False
        target.hidden = False
        target.save(update_fields=['hidden'])
        action = ModerationLog.RESTORE_ARTICLE
    else:
        if target.state != Comment.HIDDEN:
            return False
        target.state = Comment.VISIBLE
        target.save(update_fields=['state'])
        action = ModerationLog.RESTORE_COMMENT
    _log(user, action, kind, target)
    return True


def mark_restorable(entries):
    """Set entry.restorable on hide entries whose item is still hidden, in one query per kind."""
    ids = {kind: [entry.target_id for entry in entries if entry.target_kind == kind] for kind in TARGETS}
    hidden = {
        'comment': set(
            Comment.objects.filter(pk__in=ids['comment'], state=Comment.HIDDEN).values_list('pk', flat=True)
        ),
        'article': set(Article.objects.filter(pk__in=ids['article'], hidden=True).values_list('pk', flat=True)),
    }
    hides = {ModerationLog.HIDE_COMMENT, ModerationLog.HIDE_ARTICLE}
    for entry in entries:
        entry.restorable = entry.action in hides and entry.target_id in hidden.get(entry.target_kind, set())
