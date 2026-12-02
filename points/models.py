from django.contrib.auth import get_user_model
from django.db import models
from django.utils import timezone

User = get_user_model()


class XPAward(models.Model):
    """One row in the XP ledger. Rows are only ever added, never edited.

    A user's XP, level and leaderboard position are all derived from this table.
    `key` makes an award idempotent: the same user and key can be awarded once.
    """

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='xp_awards')
    reason = models.CharField(max_length=50)
    amount = models.PositiveIntegerField()
    key = models.CharField(max_length=100, null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-created_at', '-id']
        constraints = [
            models.UniqueConstraint(fields=['user', 'key'], name='unique_xp_award_key_per_user'),
        ]
        indexes = [models.Index(fields=['user', 'reason', 'created_at'])]

    def __str__(self):
        return f'{self.user.username} +{self.amount} ({self.reason})'

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError('XP awards are append-only and cannot be changed.')
        super().save(*args, **kwargs)
