from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Item:
    """An article from any source, in the one shape the rest of the app relies on."""

    source: str
    external_id: str
    title: str
    url: str  # where we send people: the source's own page for the article
    published_at: datetime
    canonical_url: str = ''  # the original address, when it differs from `url` (cross-posts)
    summary: str = ''
    image_url: str = ''
    author: str = ''
    tags: tuple = ()

    @property
    def id(self):
        return f'{self.source}:{self.external_id}'

    @property
    def dedupe_url(self):
        """The address to compare on, so a cross-post and its original count as one article."""
        return self.canonical_url or self.url
