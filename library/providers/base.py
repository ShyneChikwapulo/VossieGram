from dataclasses import dataclass, field


class ProviderError(Exception):
    """A book source could not be queried or returned something unusable."""


@dataclass
class ProviderPage:
    """One page of results from a single source, with that source's total hit count."""

    books: list = field(default_factory=list)
    total: int = 0
