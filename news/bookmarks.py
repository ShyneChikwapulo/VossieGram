from django.db import IntegrityError, transaction

from .models import Bookmark


def toggle_bookmark(user, article):
    """Save the article for the person, or unsave it if it is already saved. Returns True if saved.

    The unique constraint settles two taps racing to save the same article: the one that loses
    finds it already saved, which is the state that was asked for.
    """
    with transaction.atomic():
        deleted, _ = Bookmark.objects.filter(user=user, article=article).delete()
        if deleted:
            return False
        try:
            with transaction.atomic():
                Bookmark.objects.create(user=user, article=article)
        except IntegrityError:
            pass
        return True
