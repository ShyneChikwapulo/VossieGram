from functools import wraps
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ObjectDoesNotExist
from django.core.paginator import Paginator
from django.db.models import Count, Q, prefetch_related_objects
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from main.views import redirect_back
from points import rules as xp_rules
from points.services import award as award_xp

from . import bookmarks, commenting, engagement, moderation, ranking, rate_limit, reporting, threads, votes
from .models import Article, ArticleVote, Bookmark, Comment, ModerationLog, Report, Topic
from .topics import TOPICS

PAGE_SIZE = 20
RANK_CANDIDATES = 300  # Hot ranks this many of the newest articles, then pages through the result
SORTS = (('hot', 'Hot'), ('new', 'New'))
DEFAULT_SORT = 'hot'


def page_url(topic, number, sort=DEFAULT_SORT):
    """The Home address for a topic (or None for all), sort and page, leaving out what is the default."""
    params = []
    if topic:
        params.append(('topic', topic))
    if sort != DEFAULT_SORT:
        params.append(('sort', sort))
    if number > 1:
        params.append(('page', number))
    base = reverse('index')
    return f'{base}?{urlencode(params)}' if params else base


def page_number(raw, paginator):
    """A page number from the query string, clamped into the range that exists."""
    try:
        number = int(raw)
    except (TypeError, ValueError):
        return 1
    return min(max(number, 1), paginator.num_pages)


@login_required
@require_GET
def home(request):
    labels = dict(TOPICS)
    topic = request.GET.get('topic')
    if topic not in labels:
        topic = None  # unknown, blank or oddly cased topics show everything

    sort = request.GET.get('sort')
    if sort not in dict(SORTS):
        sort = DEFAULT_SORT

    articles = Article.objects.visible()
    if topic:
        articles = articles.filter(topics__slug=topic)
    if sort == 'hot':
        # The time-decayed ranking needs each article's votes and age, so it is worked out here
        # over the newest articles rather than in the database.
        articles = ranking.rank_articles(articles[:RANK_CANDIDATES])

    paginator = Paginator(articles, PAGE_SIZE)
    page = paginator.page(page_number(request.GET.get('page'), paginator))
    page.object_list = list(page.object_list)
    prefetch_related_objects(page.object_list, 'topics')
    engagement.attach_engagement(request.user, page.object_list)

    counts = dict(
        Topic.objects.annotate(n=Count('articles', filter=Q(articles__hidden=False)))
        .values_list('slug', 'n')
    )
    tabs = [{
        'label': 'All', 'url': page_url(None, 1, sort), 'active': topic is None,
        'count': Article.objects.visible().count(),
    }]
    tabs += [
        {'label': label, 'url': page_url(slug, 1, sort), 'active': slug == topic, 'count': counts.get(slug, 0)}
        for slug, label in TOPICS
    ]
    return render(request, 'news/home.html', {
        'page': page,
        'tabs': tabs,
        'topic': topic,
        'topic_label': labels.get(topic),
        'placeholder_covers': settings.NEWS_PLACEHOLDER_COVERS,
        'sort': sort,
        'sorts': [
            {'label': label, 'url': page_url(topic, 1, key), 'active': key == sort}
            for key, label in SORTS
        ],
        'prev_url': page_url(topic, page.number - 1, sort) if page.has_previous() else None,
        'next_url': page_url(topic, page.number + 1, sort) if page.has_next() else None,
    })


VOTE_VALUES = {'up': ArticleVote.UP, 'down': ArticleVote.DOWN}
SLOW_DOWN = 'You are going too fast. Please wait a moment and try again.'


def too_fast(request, action):
    """Whether this person is over the limit for an action; if so, they are told to slow down."""
    if not rate_limit.retry_after(action, request.user):
        return False
    messages.error(request, SLOW_DOWN)
    return True


@login_required
@require_POST
def vote(request, pk):
    """Upvote or downvote a visible article (the same vote again clears it), then go back."""
    article = get_object_or_404(Article.objects.visible(), pk=pk)
    value = VOTE_VALUES.get(request.POST.get('value'))
    if value is None:
        return HttpResponseBadRequest('Choose up or down.')
    if too_fast(request, 'vote'):
        return redirect_back(request, 'index')
    result = votes.cast_vote(request.user, article, value)
    rate_limit.record('vote', request.user)
    if result:
        # Clearing a vote earns nothing, and the key lets each article pay out only once per person,
        # so clearing and voting again, or switching up and down, cannot be used to farm XP.
        award_xp(request.user, xp_rules.ARTICLE_VOTED, key=f'vote:{article.pk}')
    return redirect_back(request, 'index')


@login_required
@require_POST
def save(request, pk):
    """Save a visible article for later, or unsave it if it is already saved, then go back."""
    article = get_object_or_404(Article.objects.visible(), pk=pk)
    if not too_fast(request, 'save'):
        bookmarks.toggle_bookmark(request.user, article)
        rate_limit.record('save', request.user)
    return redirect_back(request, 'index')


def saved_page_url(number):
    base = reverse('saved')
    return base if number <= 1 else f'{base}?page={number}'


@login_required
@require_GET
def saved(request):
    """The articles the person saved, most recently saved first."""
    saves = (
        Bookmark.objects.filter(user=request.user, article__hidden=False)
        .select_related('article')
        .prefetch_related('article__topics')
    )
    paginator = Paginator(saves, PAGE_SIZE)
    page = paginator.page(page_number(request.GET.get('page'), paginator))
    page.object_list = list(page.object_list)
    engagement.attach_engagement(request.user, [bookmark.article for bookmark in page.object_list])
    return render(request, 'news/saved.html', {
        'page': page,
        'prev_url': saved_page_url(page.number - 1) if page.has_previous() else None,
        'next_url': saved_page_url(page.number + 1) if page.has_next() else None,
        'placeholder_covers': settings.NEWS_PLACEHOLDER_COVERS,
    })


def render_discussion(request, article, status=200, error=None, draft='', reply_to=None):
    """The discussion page, optionally with an error and the text the person had written kept in its form."""
    prefetch_related_objects([article], 'topics')
    engagement.attach_engagement(request.user, [article])
    # Only one page of threads is loaded. A comment asked for by id decides which page that is.
    paginator = Paginator(threads.top_level(article).values_list('pk', flat=True), threads.PER_PAGE)
    wanted = reply_to or _as_int(request.GET.get('comment'))
    number = threads.page_number_of(article, wanted) if wanted else None
    page = paginator.page(page_number(number or request.GET.get('page'), paginator))
    roots = list(page.object_list)
    comments = article.comments.filter(Q(pk__in=roots) | Q(parent_id__in=roots)).select_related('author__profile')
    thread_list, _ = threads.build_threads(comments)
    comment_count = article.comments.visible().count()
    # What this person has already reported on the page (the article and its comments), in one query.
    reports = Report.objects.filter(reporter=request.user).filter(
        Q(article=article) | Q(comment__article=article)
    ).values_list('comment_id', 'article_id')
    reported_comments = {comment_id for comment_id, _ in reports if comment_id}
    article_reported = any(article_id for _, article_id in reports)
    open_for_replies = {thread.comment.pk for thread in thread_list if not thread.removed_label}
    return render(request, 'news/article.html', {
        'article': article,
        'threads': thread_list,
        'page': page,
        'comment_count': comment_count,
        'placeholder_covers': settings.NEWS_PLACEHOLDER_COVERS,
        'max_length': Comment.MAX_LENGTH,
        'error': error,
        'draft': draft,
        'reply_to': reply_to,
        # Which reply form gets the draft back: only one that exists, otherwise it goes in the main form.
        'draft_for': reply_to if reply_to in open_for_replies else None,
        'report_reasons': Report.REASONS,
        'reported_comments': reported_comments,
        'article_reported': article_reported,
    }, status=status)


def discussion_url(article, anchor, comment_id):
    """The discussion address for the page that holds a comment, at an anchor on it."""
    number = threads.page_number_of(article, comment_id)
    query = f'?page={number}' if number and number > 1 else ''
    return f"{reverse('article', args=[article.pk])}{query}#{anchor}"


@login_required
@require_GET
def discussion(request, pk):
    """An article with the comments on it. Only visible articles have a page."""
    article = get_object_or_404(Article.objects.visible(), pk=pk)
    return render_discussion(request, article)


def _as_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


@login_required
@require_POST
def comment(request, pk):
    """Post a comment or a reply. On a problem the page comes back with the reason and what was written."""
    article = get_object_or_404(Article.objects.visible(), pk=pk)
    body = request.POST.get('body', '')
    parent = request.POST.get('parent', '')
    try:
        created = commenting.post_comment(request.user, article, body, parent)
    except commenting.CommentRateLimited as error:
        response = render_discussion(
            request, article, status=429, error=str(error), draft=body, reply_to=_as_int(parent),
        )
        response['Retry-After'] = str(error.retry_after)
        return response
    except commenting.CommentError as error:
        return render_discussion(request, article, status=400, error=str(error), draft=body, reply_to=_as_int(parent))
    # Each comment pays once (keyed by the comment), up to the daily cap. Replying to your own comment
    # earns nothing, so a thread cannot be padded by talking to yourself, and the award is made after
    # the comment is saved so an XP problem can never lose it.
    if created.parent is None or created.parent.author_id != request.user.pk:
        award_xp(request.user, xp_rules.ARTICLE_COMMENTED, key=f'comment:{created.pk}')
    return redirect(discussion_url(article, f'comment-{created.pk}', created.pk))


@login_required
@require_POST
def comment_delete(request, pk):
    """Delete your own comment. Anyone else's looks as if it does not exist."""
    try:
        deleted = commenting.delete_comment(request.user, pk)
    except Comment.DoesNotExist:
        raise Http404
    article = Article.objects.visible().filter(pk=deleted.article_id).first()
    if article is None:
        return redirect('index')
    return redirect(discussion_url(article, 'comments', deleted.pk))


THANKS_FOR_REPORTING = 'Thanks. A moderator will take a look.'


def file_report(request, report, pk):
    """Make a report unless the person is over the limit, and leave them a message either way."""
    if too_fast(request, 'report'):
        return
    try:
        report(request.user, pk, request.POST.get('reason'), request.POST.get('details'))
    except reporting.ReportError as error:
        messages.error(request, str(error))
    else:
        rate_limit.record('report', request.user)
        messages.success(request, THANKS_FOR_REPORTING)


@login_required
@require_POST
def comment_report(request, pk):
    """Report someone else's comment. Problems and thanks come back as a message on the discussion."""
    comment = get_object_or_404(Comment.objects.visible().filter(article__hidden=False), pk=pk)
    file_report(request, reporting.report_comment, comment.pk)
    return redirect(discussion_url(comment.article, f'comment-{comment.pk}', comment.pk))


@login_required
@require_POST
def article_report(request, pk):
    """Report an article. Problems and thanks come back as a message on the discussion."""
    article = get_object_or_404(Article.objects.visible(), pk=pk)
    file_report(request, reporting.report_article, article.pk)
    return redirect('article', pk=article.pk)


def moderator_required(view):
    """Signed-out visitors sign in; anyone else who cannot moderate is told there is nothing here."""
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not moderation.can_moderate(request.user):
            raise Http404
        return view(request, *args, **kwargs)
    return login_required(wrapped)


@moderator_required
@require_GET
def moderation_queue(request):
    return render(request, 'news/moderation.html', {'cases': moderation.open_cases()})


def _moderate(request, action, kind, pk, done):
    try:
        action(request.user, kind, pk)
    except (ValueError, ObjectDoesNotExist):
        raise Http404
    messages.success(request, done)
    return redirect('moderation')


@moderator_required
@require_POST
def moderation_hide(request, kind, pk):
    return _moderate(request, moderation.hide, kind, pk, f'The {kind} is hidden.')


@moderator_required
@require_POST
def moderation_dismiss(request, kind, pk):
    return _moderate(request, moderation.dismiss, kind, pk, 'Reports dismissed.')


@moderator_required
@require_GET
def moderation_log(request):
    entries = ModerationLog.objects.select_related('moderator')
    paginator = Paginator(entries, PAGE_SIZE)
    page = paginator.page(page_number(request.GET.get('page'), paginator))
    page.object_list = list(page.object_list)
    moderation.mark_restorable(page.object_list)
    base = reverse('moderation-log')
    return render(request, 'news/moderation_log.html', {
        'page': page,
        'prev_url': f'{base}?page={page.number - 1}' if page.has_previous() else None,
        'next_url': f'{base}?page={page.number + 1}' if page.has_next() else None,
    })


@moderator_required
@require_POST
def moderation_restore(request, kind, pk):
    try:
        restored = moderation.restore(request.user, kind, pk)
    except (ValueError, ObjectDoesNotExist):
        raise Http404
    if restored:
        messages.success(request, f'The {kind} is restored.')
    else:
        messages.error(request, 'There was nothing to restore.')
    return redirect('moderation-log')
