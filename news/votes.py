"""Voting on articles. All the rules that must stay correct live here, not in the view."""
from django.db import IntegrityError, transaction
from django.db.models import F, IntegerField, Value
from django.db.models.functions import Greatest

from .models import Article, ArticleVote

ATTEMPTS = 3


def adjust_counters(article_id, up=0, down=0):
    """Add to an article's vote counters inside the database, never going below zero.

    The new value is computed by the database (F expressions), so simultaneous votes cannot
    overwrite each other. Clamping at zero means a counter that has somehow drifted can never
    make a vote, or deleting an account, fail.
    """
    Article.objects.filter(pk=article_id).update(
        upvotes=Greatest(F('upvotes') + up, Value(0), output_field=IntegerField()),
        downvotes=Greatest(F('downvotes') + down, Value(0), output_field=IntegerField()),
    )


def _current_vote(user, article):
    return ArticleVote.objects.select_for_update().filter(user=user, article=article).first()


def cast_vote(user, article, value):
    """Vote `value` (ArticleVote.UP or DOWN) on `article` and return the vote that results.

    A first vote is recorded, the same vote again clears it (returns 0), and the opposite vote
    switches it. The one-vote-per-person rule is enforced by a database constraint, so if two
    requests race to make a first vote, the loser looks again and treats the other's as existing.
    Removing a vote goes through the post_delete receiver in news.signals, which takes it out of
    the counters, so the counters follow every way a vote can disappear.
    """
    if isinstance(value, bool) or value not in (ArticleVote.UP, ArticleVote.DOWN):
        raise ValueError('A vote is ArticleVote.UP or ArticleVote.DOWN.')

    with transaction.atomic():
        for _ in range(ATTEMPTS):
            vote = _current_vote(user, article)
            if vote is None:
                try:
                    with transaction.atomic():
                        ArticleVote.objects.create(user=user, article=article, value=value)
                except IntegrityError:
                    continue  # another request voted a moment ago; look again
                adjust_counters(article.pk, up=int(value == ArticleVote.UP), down=int(value == ArticleVote.DOWN))
                return value
            if vote.value == value:
                vote.delete()
                return 0
            vote.value = value
            vote.save(update_fields=['value'])
            adjust_counters(article.pk, up=value, down=-value)  # one goes up and the other down
            return value
    raise RuntimeError('The vote could not be recorded.')
