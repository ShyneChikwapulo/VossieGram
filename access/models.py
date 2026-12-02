import secrets

from django.contrib.auth import get_user_model
from django.db import models
from django.db.models import Q
from django.utils import timezone

User = get_user_model()

# No I, O, 0 or 1, so a code read aloud or copied by hand is not misread.
ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
CODE_LENGTH = 8


def generate_code():
    return ''.join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))


class InviteCodeQuerySet(models.QuerySet):
    def available(self):
        """Codes that are not used up and have not expired."""
        return self.filter(used_by__isnull=True).filter(
            Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now())
        )


class InviteCode(models.Model):
    """A single-use code that lets one person create an account."""

    code = models.CharField(max_length=CODE_LENGTH, unique=True, default=generate_code, editable=False)
    note = models.CharField(max_length=100, blank=True, help_text='Who or what this code is for.')
    created_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name='invites_created',
    )
    created_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField(null=True, blank=True)
    used_by = models.OneToOneField(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name='invite_used',
    )
    used_at = models.DateTimeField(null=True, blank=True)

    objects = InviteCodeQuerySet.as_manager()

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.display_code

    @property
    def display_code(self):
        return f'{self.code[:4]}-{self.code[4:]}'

    @property
    def is_available(self):
        if self.used_by_id is not None:
            return False
        return self.expires_at is None or self.expires_at > timezone.now()

    @staticmethod
    def normalise(typed):
        """Upper-case the code and drop spaces and dashes, so it can be typed loosely."""
        return ''.join(character for character in typed.upper() if character.isalnum())

    @classmethod
    def redeem(cls, typed, user):
        """Mark a code as used by `user`. Returns False if it is unknown, used or expired.

        This is one conditional UPDATE, so two people submitting the same code at the
        same moment cannot both succeed: only one row can match `used_by IS NULL`.
        """
        code = cls.normalise(typed)
        if not code:
            return False
        updated = cls.objects.available().filter(code=code).update(
            used_by=user, used_at=timezone.now(),
        )
        return updated == 1
