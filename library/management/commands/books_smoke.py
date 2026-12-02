from django.core.management.base import BaseCommand, CommandError

from library.providers.base import BookNotFound, ProviderError
from library.service import PROVIDERS

QUERIES = {
    'openstax': 'algebra',
    'openlibrary': 'calculus',
    'internetarchive': 'algebra',
    'gutendex': 'algebra',
}


class Command(BaseCommand):
    help = (
        'Make one real search and one real detail lookup per book source and report '
        'the outcome. Needs network access; use it to check the live APIs.'
    )

    def handle(self, *args, **options):
        failures = []
        for name, provider in PROVIDERS.items():
            query = QUERIES.get(name, 'books')
            try:
                page = provider.search(query)
                if not page.books:
                    raise ProviderError('the search returned no books')
                first = page.books[0]
                self.stdout.write(
                    f'ok    {name}: search "{query}" -> {page.total} results, first: {first.title}'
                )
                detail = provider.detail(first.external_id)
                self.stdout.write(
                    f'ok    {name}: detail {first.external_id} -> '
                    f'{len(detail.description)} characters of description, access: {detail.access}'
                )
            except (ProviderError, BookNotFound) as error:
                failures.append(name)
                self.stderr.write(f'FAIL  {name}: {type(error).__name__}: {error}')

        if failures:
            raise CommandError(f'{len(failures)} source(s) failed: {", ".join(failures)}')
