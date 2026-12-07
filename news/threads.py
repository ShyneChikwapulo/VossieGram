"""Turning a flat list of comments into threads, and deciding what a reader gets to see.

A visible comment is shown with its visible replies. A removed comment (deleted by its author or hidden
by a moderator) disappears unless visible replies hang from it, in which case a placeholder keeps the
thread readable. The text of a removed comment is never exposed. Only visible comments are counted.
"""
from dataclasses import dataclass, field

from .models import Comment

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
