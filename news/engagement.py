from django.db.models import Count

from .models import ArticleVote, Bookmark, Comment


def attach_engagement(user, articles):
    """Set `my_vote` (1, -1 or 0) and `saved` on each article for this person, in two queries.

    Looking these up per card would add two queries for every article on the page; asking for the
    whole page at once keeps the cost the same however many cards there are.
    """
    articles = list(articles)
    ids = [article.pk for article in articles]
    if ids:
        votes = dict(ArticleVote.objects.filter(user=user, article_id__in=ids).values_list('article_id', 'value'))
        saved = set(Bookmark.objects.filter(user=user, article_id__in=ids).values_list('article_id', flat=True))
        # Visible comments, replies included, for the whole page in one grouped query.
        comments = dict(
            Comment.objects.visible().filter(article_id__in=ids).order_by()
            .values_list('article_id').annotate(total=Count('id'))
        )
    else:
        votes, saved, comments = {}, set(), {}
    for article in articles:
        article.my_vote = votes.get(article.pk, 0)
        article.saved = article.pk in saved
        article.comment_count = comments.get(article.pk, 0)
    return articles
