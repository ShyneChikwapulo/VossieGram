import hashlib

from django.db import models
from django.utils import timezone

from . import sources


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
