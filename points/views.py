from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_GET

from . import levels, services

BOARD_SIZE = 25
PERIOD_WEEK = 'week'
PERIOD_ALL = 'all'
TABS = ((PERIOD_WEEK, 'This week'), (PERIOD_ALL, 'All time'))


@login_required
@require_GET
def leaderboard(request):
    period = request.GET.get('period')
    if period not in (PERIOD_WEEK, PERIOD_ALL):
        period = PERIOD_WEEK

    since = services.week_start() if period == PERIOD_WEEK else None
    entries = services.leaderboard(limit=BOARD_SIZE, since=since)

    # XP shown is for the period, but a level is always earned over all time.
    totals = services.totals([entry.user.pk for entry in entries] + [request.user.pk])
    rows = [
        {
            'rank': entry.rank,
            'user': entry.user,
            'xp': entry.xp,
            'level': levels.level_for(totals.get(entry.user.pk, 0)),
            'is_you': entry.user.pk == request.user.pk,
        }
        for entry in entries
    ]
    return render(request, 'points/leaderboard.html', {
        'rows': rows,
        'period': period,
        'tabs': [
            {'label': label, 'url': f"{reverse('leaderboard')}?period={key}", 'active': key == period}
            for key, label in TABS
        ],
        'progress': levels.progress(totals.get(request.user.pk, 0)),
    })
