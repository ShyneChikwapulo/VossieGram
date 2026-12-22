"""/healthz says the process is up; /readyz says it can reach the database and cache.

Both are answered before every other middleware, so a load balancer calling by IP address is not
refused by ALLOWED_HOSTS and no session is read.
"""
import logging

from django.core.cache import cache
from django.db import connection
from django.http import HttpResponseNotAllowed, JsonResponse

logger = logging.getLogger(__name__)


def check_database():
    with connection.cursor() as cursor:
        cursor.execute('SELECT 1')


def check_cache():
    cache.set('health:ready', 1, timeout=10)


CHECKS = {'database': check_database, 'cache': check_cache}


def readiness():
    results = {}
    for name, check in CHECKS.items():
        try:
            check()
            results[name] = 'ok'
        except Exception:
            # The details go to the log only: they can contain addresses and passwords.
            logger.exception('Readiness check failed: %s', name)
            results[name] = 'error'
    ready = all(result == 'ok' for result in results.values())
    return JsonResponse(
        {'status': 'ok' if ready else 'unavailable', 'checks': results},
        status=200 if ready else 503,
    )


class HealthCheckMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path not in ('/healthz', '/readyz'):
            return self.get_response(request)
        if request.method not in ('GET', 'HEAD'):
            return HttpResponseNotAllowed(['GET', 'HEAD'])
        if request.path == '/healthz':
            return JsonResponse({'status': 'ok'})
        return readiness()
