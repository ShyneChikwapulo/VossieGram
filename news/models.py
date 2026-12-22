import hashlib

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from . import sources

User = get_user_model()


def hash_url(url):
    """The fingerprint used to recognise the same link arriving from two sources."""
    return hashlib.sha256(url.encode()).hexdigest()


class Topic(models.Model):
    slug = models.SlugField(max_length=30, unique=True)
    label = models.CharField(max_length=50)

    class Meta:
        ordering = ['slug']

    def __str__(self):
        return self.label


class ArticleQuerySet(models.QuerySet):
    def visible(self):
        return self.filter(hidden=False)


class Article(models.Model):
    """A link to an article elsewhere. Only metadata is stored; the article stays at its source."""

    source = models.CharField(max_length=20)
    external_id = models.CharField(max_length=100)
    title = models.CharField(max_length=300)
    url = models.URLField(max_length=2000)
    # Hash of the canonical form of the URL (a hash keeps the unique index small and portable).
    url_hash = models.CharField(max_length=64, unique=True)
    summary = models.CharField(max_length=300, blank=True)
    image_url = models.URLField(max_length=2000, blank=True)
    author = models.CharField(max_length=100, blank=True)
    published_at = models.DateTimeField()
    fetched_at = models.DateTimeField(default=timezone.now)
    topics = models.ManyToManyField(Topic, related_name='articles', blank=True)
    hidden = models.BooleanField(default=False)
    # Kept in step with the ArticleVote rows (see news.votes), so the feed can be ranked without counting.
    upvotes = models.PositiveIntegerField(default=0)
    downvotes = models.PositiveIntegerField(default=0)

    objects = ArticleQuerySet.as_manager()

    class Meta:
        ordering = ['-published_at', '-id']
        constraints = [
            models.UniqueConstraint(fields=['source', 'external_id'], name='unique_article_per_source'),
        ]
        indexes = [models.Index(fields=['hidden', '-published_at'])]

    def __str__(self):
        return self.title

    @property
    def source_label(self):
        return sources.label(self.source)

    @property
    def score(self):
        return self.upvotes - self.downvotes


class ArticleVote(models.Model):
    """One person's vote on one article. Changing or clearing a vote changes or deletes this row."""

    UP = 1
    DOWN = -1

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='article_votes')
    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name='votes')
    value = models.SmallIntegerField(choices=[(UP, 'Upvote'), (DOWN, 'Downvote')])
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'article'], name='one_vote_per_user_per_article'),
            models.CheckConstraint(condition=models.Q(value__in=[1, -1]), name='article_vote_is_up_or_down'),
        ]

    def __str__(self):
        return f'{self.user.username} {"+" if self.value == self.UP else "-"}1 on {self.article_id}'


class Bookmark(models.Model):
    """An article a person has saved to read later."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='article_bookmarks')
    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name='bookmarks')
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-created_at', '-id']
        constraints = [
            models.UniqueConstraint(fields=['user', 'article'], name='one_bookmark_per_user_per_article'),
        ]

    def __str__(self):
        return f'{self.user.username} saved {self.article_id}'


class CommentQuerySet(models.QuerySet):
    def visible(self):
        return self.filter(state=Comment.VISIBLE)


class Comment(models.Model):
    """A comment on an article, or a reply to one (replies go one level deep).

    Removal is soft: a comment is deleted by its author or hidden by a moderator by changing its
    state, so a thread keeps its shape when a comment in the middle goes.
    """

    VISIBLE = 'visible'
    DELETED = 'deleted'
    HIDDEN = 'hidden'
    STATES = [
        (VISIBLE, 'Visible'),
        (DELETED, 'Deleted by its author'),
        (HIDDEN, 'Hidden by a moderator'),
    ]
    MAX_LENGTH = 1000

    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name='comments')
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name='article_comments')
    parent = models.ForeignKey('self', null=True, blank=True, on_delete=models.CASCADE, related_name='replies')
    body = models.TextField()
    state = models.CharField(max_length=10, choices=STATES, default=VISIBLE)
    created_at = models.DateTimeField(default=timezone.now)

    objects = CommentQuerySet.as_manager()

    class Meta:
        ordering = ['created_at', 'id']
        indexes = [models.Index(fields=['article', 'state', 'created_at'])]

    def __str__(self):
        return f'Comment {self.pk} by {self.author.username} on article {self.article_id}'

    def clean(self):
        errors = {}
        self.body = (self.body or '').strip()
        if not self.body:
            errors['body'] = 'Write something first.'
        elif len(self.body) > self.MAX_LENGTH:
            errors['body'] = f'Comments can be at most {self.MAX_LENGTH} characters.'

        if self.parent_id:
            if self.parent.parent_id is not None:
                errors['parent'] = 'You can reply to a comment, but not to a reply.'
            elif self.parent.article_id != self.article_id:
                errors['parent'] = 'That comment belongs to a different article.'
        if errors:
            raise ValidationError(errors)


class ReportQuerySet(models.QuerySet):
    def open(self):
        return self.filter(status=Report.OPEN)


class Report(models.Model):
    """Someone asking moderators to look at one comment or one article."""

    SPAM = 'spam'
    ABUSE = 'abuse'
    OFF_TOPIC = 'off_topic'
    OTHER = 'other'
    REASONS = [
        (SPAM, 'Spam or advertising'),
        (ABUSE, 'Abusive or harassing'),
        (OFF_TOPIC, 'Off topic'),
        (OTHER, 'Something else'),
    ]
    OPEN = 'open'
    ACTIONED = 'actioned'
    DISMISSED = 'dismissed'
    STATUSES = [(OPEN, 'Open'), (ACTIONED, 'Actioned'), (DISMISSED, 'Dismissed')]
    DETAILS_LENGTH = 300

    reporter = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reports_made')
    comment = models.ForeignKey(Comment, null=True, blank=True, on_delete=models.CASCADE, related_name='reports')
    article = models.ForeignKey(Article, null=True, blank=True, on_delete=models.CASCADE, related_name='reports')
    reason = models.CharField(max_length=10, choices=REASONS)
    details = models.CharField(max_length=DETAILS_LENGTH, blank=True)
    status = models.CharField(max_length=10, choices=STATUSES, default=OPEN)
    created_at = models.DateTimeField(default=timezone.now)
    reviewed_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name='reports_reviewed',
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)

    objects = ReportQuerySet.as_manager()

    class Meta:
        ordering = ['-created_at', '-id']
        permissions = [('can_moderate', 'Can review reports and hide or restore comments and articles')]
        constraints = [
            models.CheckConstraint(
                condition=(
                    (models.Q(comment__isnull=False) & models.Q(article__isnull=True))
                    | (models.Q(comment__isnull=True) & models.Q(article__isnull=False))
                ),
                name='report_has_exactly_one_target',
            ),
            models.UniqueConstraint(
                fields=['reporter', 'comment'], condition=models.Q(comment__isnull=False),
                name='one_report_per_user_per_comment',
            ),
            models.UniqueConstraint(
                fields=['reporter', 'article'], condition=models.Q(article__isnull=False),
                name='one_report_per_user_per_article',
            ),
        ]

    def __str__(self):
        return f'{self.get_reason_display()} report on {self.target_kind} {self.comment_id or self.article_id}'

    @property
    def target(self):
        return self.comment if self.comment_id else self.article

    @property
    def target_kind(self):
        return 'comment' if self.comment_id else 'article'

    def clean(self):
        if bool(self.comment_id) == bool(self.article_id):
            raise ValidationError('A report is about exactly one comment or one article.')


class ModerationLog(models.Model):
    """What a moderator did. It keeps a text summary rather than a link to the item, so the entry
    outlives the item and the moderator's account."""

    HIDE_COMMENT = 'hide_comment'
    RESTORE_COMMENT = 'restore_comment'
    HIDE_ARTICLE = 'hide_article'
    RESTORE_ARTICLE = 'restore_article'
    DISMISS = 'dismiss'
    ACTIONS = [
        (HIDE_COMMENT, 'Hid a comment'),
        (RESTORE_COMMENT, 'Restored a comment'),
        (HIDE_ARTICLE, 'Hid an article'),
        (RESTORE_ARTICLE, 'Restored an article'),
        (DISMISS, 'Dismissed reports'),
    ]

    moderator = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name='moderation_actions',
    )
    action = models.CharField(max_length=20, choices=ACTIONS)
    target_kind = models.CharField(max_length=10)
    target_id = models.PositiveBigIntegerField()
    summary = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-created_at', '-id']

    def __str__(self):
        who = self.moderator.username if self.moderator_id else 'a deleted account'
        return f'{who}: {self.get_action_display()} ({self.target_kind} {self.target_id})'
