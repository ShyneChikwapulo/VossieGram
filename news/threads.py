"""Turning a flat list of comments into threads, and deciding what a reader gets to see.

A visible comment is shown with its visible replies. A removed comment (deleted by its author or hidden
by a moderator) disappears unless visible replies hang from it, in which case a placeholder keeps the
thread readable. The text of a removed comment is never exposed. Only visible comments are counted.
"""
from dataclasses import dataclass, field

from django.db.models import Exists, OuterRef, Q

from .models import Comment

PER_PAGE = 20  # top-level threads; their replies come with them

REMOVED_LABELS = {
    Comment.DELETED: '[deleted]',
    Comment.HIDDEN: '[removed by a moderator]',
}


@dataclass
class Thread:
    comment: object
    replies: list = field(default_factory=list)
    removed_label: str | None = None

    @property
    def text(self):
        return None if self.removed_label else self.comment.body


def build_threads(comments):
    """Return (threads, count) for comments given oldest first: top-level threads and how many are visible."""
    comments = list(comments)
    visible_replies = {}
    for comment in comments:
        if comment.parent_id is not None and comment.state == Comment.VISIBLE:
            visible_replies.setdefault(comment.parent_id, []).append(comment)

    threads, count = [], 0
    for comment in comments:
        if comment.parent_id is not None:
            continue
        replies = visible_replies.get(comment.pk, [])
        if comment.state == Comment.VISIBLE:
            threads.append(Thread(comment, replies))
            count += 1 + len(replies)
        elif replies:
            threads.append(Thread(comment, replies, REMOVED_LABELS.get(comment.state, '[removed]')))
            count += len(replies)
    return threads, count


def top_level(article):
    """The comments that start a thread a reader can see, oldest first."""
    replies = Comment.objects.filter(parent_id=OuterRef('pk'), state=Comment.VISIBLE)
    return article.comments.filter(parent__isnull=True).filter(Q(state=Comment.VISIBLE) | Exists(replies))


def page_number_of(article, comment_id):
    """The page a comment is on (a reply is on its thread's page), or None if this article has no such comment."""
    if not 0 < comment_id < 2 ** 63:
        return None
    found = article.comments.filter(pk=comment_id).values_list('parent_id', 'pk').first()
    if found is None:
        return None
    root = article.comments.values('pk', 'created_at').get(pk=found[0] or found[1])
    earlier = top_level(article).filter(
        Q(created_at__lt=root['created_at']) | Q(created_at=root['created_at'], pk__lt=root['pk'])
    ).count()
    return earlier // PER_PAGE + 1
