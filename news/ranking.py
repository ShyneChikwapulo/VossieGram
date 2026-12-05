"""Ranking articles for the Hot tab.

The classic time-decayed formula: (votes + 1) / (age in hours + 2) ** 1.5, where votes is upvotes minus
downvotes. An article nobody has voted on is still worth something and fades as it ages; votes lift it;
and a net-downvoted article drops to zero or below, under everything that has not been voted down.
With no votes at all, the order is exactly newest first.
"""
from django.utils import timezone

GRAVITY = 1.5


def hot_score(votes, age_hours):
    return (votes + 1) / (max(age_hours, 0) + 2) ** GRAVITY


def rank_articles(articles, now=None):
    """The articles best first, as a new list. Ties go to the newer article, then the higher id."""
    now = now or timezone.now()

    def key(article):
        age_hours = (now - article.published_at).total_seconds() / 3600
        return (hot_score(article.score, age_hours), article.published_at, article.pk)

    return sorted(articles, key=key, reverse=True)
