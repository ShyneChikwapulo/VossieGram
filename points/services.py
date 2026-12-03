from dataclasses import dataclass
from datetime import timedelta, timezone as dt_timezone

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import Max, Sum
from django.utils import timezone

from . import rules
from .models import XPAward

User = get_user_model()
DEFAULT_LEADERBOARD_SIZE = 10


def _utc_midnight(when):
    return when.astimezone(dt_timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)


def _awarded_that_day(user, reason, when):
    start = _utc_midnight(when)
    return XPAward.objects.filter(
        user=user, reason=reason, created_at__gte=start, created_at__lt=start + timedelta(days=1),
    ).count()


def award(user, reason, key=None, *, when=None):
    """Award the XP that the rules give for `reason`, or return None if nothing is awarded.

    Nothing is awarded when `key` was already used for this user (so retries and
    repeated requests are harmless) or when the reason's daily cap is reached. The
    amount comes from the rules table; callers cannot choose it. The cap check and
    the insert are separate statements, so two simultaneous awards can overshoot a
    cap by one; the key constraint, which guards double-awarding, is exact.
    """
    rule = rules.RULES.get(reason)
    if rule is None:
        raise ValueError(f'Unknown XP reason: {reason!r}')

    when = when or timezone.now()
    if rule.daily_cap is not None and _awarded_that_day(user, reason, when) >= rule.daily_cap:
        return None

    try:
        with transaction.atomic():
            return XPAward.objects.create(
                user=user, reason=reason, amount=rule.amount, key=key, created_at=when,
            )
    except IntegrityError:
        if key is None:
            raise
        return None  # this user was already awarded for this key


def total_xp(user):
    return XPAward.objects.filter(user=user).aggregate(total=Sum('amount'))['total'] or 0


def week_start(when=None):
    """Monday 00:00 UTC of the week containing `when` (now by default)."""
    midnight = _utc_midnight(when or timezone.now())
    return midnight - timedelta(days=midnight.weekday())


@dataclass(frozen=True)
class LeaderboardEntry:
    rank: int
    user: User
    xp: int


def leaderboard(limit=DEFAULT_LEADERBOARD_SIZE, since=None):
    """The top users by XP, optionally counting only awards made at or after `since`.

    Users with no XP in the period and inactive users are left out. Equal totals go to
    whoever reached them first (their latest award is earlier), so the order is stable
    and rewards getting there first. Two queries: one grouped sum, one for the users.
    """
    if limit < 1:
        raise ValueError('The limit must be at least 1.')

    awards = XPAward.objects.filter(user__is_active=True)
    if since is not None:
        awards = awards.filter(created_at__gte=since)
    rows = list(
        awards.values('user_id')
        .annotate(xp=Sum('amount'), reached=Max('created_at'))
        .order_by('-xp', 'reached', 'user_id')[:limit]
    )
    users = User.objects.select_related('profile').in_bulk([row['user_id'] for row in rows])
    return [
        LeaderboardEntry(rank=rank, user=users[row['user_id']], xp=row['xp'])
        for rank, row in enumerate(rows, start=1)
    ]


def totals(user_ids):
    """All-time XP for each of the given users, as {user_id: xp}. Users with no XP are omitted."""
    user_ids = list(user_ids)
    if not user_ids:
        return {}
    rows = (
        XPAward.objects.filter(user_id__in=user_ids)
        .values_list('user_id')
        .annotate(total=Sum('amount'))
    )
    return dict(rows)
