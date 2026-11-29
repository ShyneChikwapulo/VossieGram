from dataclasses import dataclass, field


class ProviderError(Exception):
    """A book source could not be queried or returned something unusable."""


class BookNotFound(Exception):
    """The requested book does not exist at the source, or its id is malformed."""


@dataclass
class ProviderPage:
    """One page of results from a single source."""

    books: list = field(default_factory=list)
    total: int = 0
    has_more: bool = False
