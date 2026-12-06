from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import ArticleVote
from .votes import adjust_counters


@receiver(post_delete, sender=ArticleVote)
def take_vote_out_of_the_counters(sender, instance, **kwargs):
    """Whenever a vote row goes (cleared, bulk-deleted, or removed with its user), uncount it."""
    if instance.value == ArticleVote.UP:
        adjust_counters(instance.article_id, up=-1)
    else:
        adjust_counters(instance.article_id, down=-1)
