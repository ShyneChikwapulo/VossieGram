from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from access.models import InviteCode

MAX_COUNT = 500
NOTE_LENGTH = InviteCode._meta.get_field('note').max_length


class Command(BaseCommand):
    help = 'Create single-use invite codes and print them, one per line.'

    def add_arguments(self, parser):
        parser.add_argument('--count', type=int, default=1, help=f'How many codes (1 to {MAX_COUNT}).')
        parser.add_argument('--note', default='', help='Who or what the codes are for.')
        parser.add_argument('--expires-days', type=int, default=None, help='Days until the codes expire.')

    def handle(self, *args, **options):
        count, note, days = options['count'], options['note'].strip(), options['expires_days']
        if not 1 <= count <= MAX_COUNT:
            raise CommandError(f'--count must be between 1 and {MAX_COUNT}.')
        if days is not None and days < 1:
            raise CommandError('--expires-days must be at least 1.')
        if len(note) > NOTE_LENGTH:
            raise CommandError(f'--note must be {NOTE_LENGTH} characters or fewer.')

        expires_at = timezone.now() + timedelta(days=days) if days else None
        with transaction.atomic():
            invites = [InviteCode.objects.create(note=note, expires_at=expires_at) for _ in range(count)]

        self.stdout.write(self.style.SUCCESS(f'Created {count} invite code{"s" if count != 1 else ""}:'))
        for invite in invites:
            self.stdout.write(invite.display_code)
