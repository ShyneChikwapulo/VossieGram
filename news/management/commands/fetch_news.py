from django.core.management.base import BaseCommand, CommandError

from news import service


class Command(BaseCommand):
    help = (
        'Fetch articles from the news sources switched on by NEWS_SOURCES and store them. '
        'Meant to be run on a schedule. Exits with an error only if every source failed.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--source', action='append', default=[], metavar='NAME',
            help='Fetch only this source (can be repeated). It must be switched on in NEWS_SOURCES.',
        )

    def handle(self, *args, **options):
        known = [provider_class.name for provider_class in service.PROVIDER_CLASSES]
        requested = options['source']
        for name in requested:
            if name not in known:
                raise CommandError(f'Unknown source "{name}". Choose from: {", ".join(known)}.')

        providers = service.default_providers()
        if requested:
            enabled = {provider.name for provider in providers}
            for name in requested:
                if name not in enabled:
                    raise CommandError(f'Source "{name}" is switched off by NEWS_SOURCES.')
            providers = [provider for provider in providers if provider.name in requested]

        if not providers:
            self.stdout.write('No news sources are enabled.')
            return

        results = service.ingest(providers)
        for result in results:
            if result.ok:
                self.stdout.write(
                    f'ok    {result.source}: {result.fetched} fetched, {result.created} created, '
                    f'{result.updated} updated, {result.duplicates} duplicates, {result.skipped} skipped'
                )
            else:
                self.stderr.write(f'FAIL  {result.source}: {result.error}')

        succeeded = sum(result.ok for result in results)
        if succeeded == 0:
            raise CommandError('every source failed')
        self.stdout.write(f'Done: {succeeded} of {len(results)} sources succeeded.')
