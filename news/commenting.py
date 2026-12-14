"""Posting comments. Every rule about what may be posted lives here, not in the view."""
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.utils import timezone

from . import comment_throttle
from .models import Comment

DUPLICATE_WINDOW = timedelta(minutes=5)


class CommentError(Exception):
    """The comment cannot be posted; the message says why, in words a reader can act on."""


class CommentRateLimited(CommentError):
    def __init__(self, retry_after):
        super().__init__('You are commenting too quickly. Please wait a moment and try again.')
        self.retry_after = retry_after


def _parent(article, raw):
    """The comment being replied to, which must be a visible top-level comment on this same article."""
    if raw in (None, ''):
        return None
    try:
        pk = int(raw)
    except (TypeError, ValueError):
        raise CommentError('You can only reply to an existing comment on this article.')
    parent = Comment.objects.filter(pk=pk, article=article).first()
    if parent is None or parent.state != Comment.VISIBLE or parent.parent_id is not None:
        raise CommentError('You can only reply to an existing comment on this article.')
    return parent


def post_comment(user, article, body, parent=None):
    """Post a comment (or a reply) and return it, or raise CommentError.

    The checks, in order: the posting limit, that a reply is to a visible top-level comment on this
    article, that the text is present and not too long, and that it is not the same words this person
    posted on this article a few minutes ago (deleted comments count, so delete-and-repost does not
    get around that). Only a comment that is posted counts towards the limit.
    """
    wait = comment_throttle.retry_after(user)
    if wait:
        raise CommentRateLimited(wait)

    comment = Comment(article=article, author=user, body=body or '', parent=_parent(article, parent))
    try:
        comment.clean()
    except ValidationError as error:
        raise CommentError(error.messages[0])

    recent = Comment.objects.filter(
        author=user, article=article, body=comment.body, created_at__gte=timezone.now() - DUPLICATE_WINDOW,
    )
    if recent.exists():
        raise CommentError('You already posted that on this article a moment ago.')

    comment.save()
    comment_throttle.record(user)
    return comment


def delete_comment(user, comment_id):
    """Delete the person's own comment (softly, so replies keep their place) and return it.

    Raises Comment.DoesNotExist for an unknown comment and for someone else's, so the answer never
    reveals whether another person's comment exists. A comment a moderator hid stays hidden: deleting
    it must not undo the moderation.
    """
    comment = Comment.objects.get(pk=comment_id, author=user)
    if comment.state == Comment.VISIBLE:
        comment.state = Comment.DELETED
        comment.save(update_fields=['state'])
    return comment
