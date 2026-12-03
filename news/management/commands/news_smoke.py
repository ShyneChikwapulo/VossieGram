from django.core.management.base import BaseCommand, CommandError

from news import service
from news.classify import classify
from news.providers.base import ProviderError
from news.text import truncate


def printable(text, limit=80):
    """Text from a source made safe to print: one line, no control characters, shortened."""
    text = ' '.join(str(text).split())
    return truncate(''.join(character for character in text if character.isprintable()), limit)


class Command(BaseCommand):
    help = (
        'Fetch once from every real news source and report the outcome, without storing anything. '
        'Needs network access; use it to check the live sources.'
    )

    def handle(self, *args, **options):
        failures = []
        for provider_class in service.PROVIDER_CLASSES:
            name = provider_class.name
            try:
                items = provider_class().fetch()
                if not items:
                    raise ProviderError('returned no articles')
                with_topic = sum(1 for item in items if classify(item.tags, item.title))
                self.stdout.write(
                    f'ok    {name}: {len(items)} articles ({with_topic} with a topic), '
                    f'first: {printable(items[0].title)}'
                )
            except Exception as error:  # a diagnostic: report every kind of failure and carry on
                failures.append(name)
                self.stderr.write(f'FAIL  {name}: {type(error).__name__}: {printable(error)}')

        if failures:
            raise CommandError(f'{len(failures)} source(s) failed: {", ".join(failures)}')
