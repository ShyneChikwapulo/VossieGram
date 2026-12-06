import hashlib

from django.contrib.auth import get_user_model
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
            models.CheckConstraint(check=models.Q(value__in=[1, -1]), name='article_vote_is_up_or_down'),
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
