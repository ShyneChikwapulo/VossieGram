import time
from functools import wraps
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.http import Http404, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_GET

from .providers.base import BookNotFound, ProviderError
from .service import KIND_ALL, KINDS, PROVIDERS, get_book, search_books

MAX_QUERY_LENGTH = 200
MAX_PAGE = 50
PER_PAGE = 20


def json_error(code, message, status, headers=None):
    response = JsonResponse({'error': code, 'message': message}, status=status)
    for name, value in (headers or {}).items():
        response[name] = value
    return response


def check_rate_limit(user_id):
    """Count a request for this user in the current window. Returns (allowed, retry_after)."""
    limit, window = settings.BOOKS_API_RATE_LIMIT, settings.BOOKS_API_RATE_WINDOW
    now = int(time.time())
    key = f'library:rate:v1:{user_id}:{now // window}'
    cache.add(key, 0, window)
    try:
        count = cache.incr(key)
    except ValueError:  # the window expired between add and incr
        cache.set(key, 1, window)
        count = 1
    return count <= limit, window - now % window


def api_endpoint(view):
    """GET-only JSON endpoint for signed-in users, with a per-user rate limit."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return json_error('authentication_required', 'Sign in to use the books API.', 401)
        allowed, retry_after = check_rate_limit(request.user.pk)
        if not allowed:
            return json_error(
                'rate_limited', 'Too many requests. Try again shortly.', 429,
                headers={'Retry-After': str(retry_after)},
            )
        return view(request, *args, **kwargs)

    return require_GET(wrapper)


@api_endpoint
def search(request):
    query = ' '.join(request.GET.get('q', '').split())
    kind = request.GET.get('kind', KIND_ALL)
    try:
        page = int(request.GET.get('page', 1))
    except ValueError:
        page = 0

    if len(query) > MAX_QUERY_LENGTH:
        return json_error('invalid_query', f'q must be at most {MAX_QUERY_LENGTH} characters.', 400)
    if kind not in KINDS:
        return json_error('invalid_kind', f'kind must be one of: {", ".join(KINDS)}.', 400)
    if not 1 <= page <= MAX_PAGE:
        return json_error('invalid_page', f'page must be a number from 1 to {MAX_PAGE}.', 400)

    result = search_books(query, kind=kind, page=page, per_page=PER_PAGE)
    return JsonResponse({
        'query': query,
        'kind': kind,
        'page': result.page,
        'total': result.total,
        'has_more': result.has_more,
        'unavailable': result.failed,
        'results': [book.to_dict() for book in result.books],
    })


@api_endpoint
def book_detail(request, provider, external_id):
    try:
        book = get_book(provider, external_id)
    except BookNotFound:
        return json_error('not_found', 'No such book.', 404)
    except ProviderError:
        return json_error('source_unavailable', 'The source of this book could not be reached.', 502)
    return JsonResponse({'book': book.to_dict()})


# --- Pages -------------------------------------------------------------------

TABS = (
    (KIND_ALL, 'All books'),
    ('textbooks', 'Textbooks'),
    ('free', 'Free to read'),
)


def library_url(query, kind, page=None):
    params = {}
    if query:
        params['q'] = query
    params['kind'] = kind
    if page and page > 1:
        params['page'] = page
    return f"{reverse('library')}?{urlencode(params)}"


@login_required
def library(request):
    query = ' '.join(request.GET.get('q', '').split())[:MAX_QUERY_LENGTH]
    kind = request.GET.get('kind', KIND_ALL)
    if kind not in KINDS:
        kind = KIND_ALL
    try:
        page = int(request.GET.get('page', 1))
    except ValueError:
        page = 1
    page = min(max(page, 1), MAX_PAGE)

    result = search_books(query, kind=kind, page=page, per_page=PER_PAGE)
    return render(request, 'library/index.html', {
        'query': query,
        'kind': kind,
        'tabs': [
            {'label': label, 'url': library_url(query, tab_kind), 'active': tab_kind == kind}
            for tab_kind, label in TABS
        ],
        'books': result.books,
        'unavailable': result.failed,
        'prev_url': library_url(query, kind, page - 1) if page > 1 else '',
        'next_url': library_url(query, kind, page + 1) if result.has_more else '',
    })


@login_required
def book(request, provider, external_id):
    try:
        item = get_book(provider, external_id)
    except BookNotFound:
        raise Http404('No such book')
    except ProviderError:
        source = PROVIDERS[provider].label if provider in PROVIDERS else 'The source'
        return render(request, 'library/unavailable.html', {'source': source}, status=502)
    return render(request, 'library/book.html', {'book': item})
