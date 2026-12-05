from .models import ArticleVote, Bookmark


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
    else:
        votes, saved = {}, set()
    for article in articles:
        article.my_vote = votes.get(article.pk, 0)
        article.saved = article.pk in saved
    return articles
