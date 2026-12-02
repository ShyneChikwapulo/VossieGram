from datetime import timedelta, timezone as dt_timezone

from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone

from . import rules
from .models import XPAward


def _awarded_that_day(user, reason, when):
    start = when.astimezone(dt_timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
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
