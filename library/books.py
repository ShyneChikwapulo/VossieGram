from dataclasses import asdict, dataclass

ACCESS_OPEN = 'open'      # free to read or download
ACCESS_BORROW = 'borrow'  # digital lending, needs an account at the source
ACCESS_INFO = 'info'      # catalogue entry only


@dataclass(frozen=True)
class Download:
    label: str
    url: str


@dataclass(frozen=True)
class Book:
    """A book from any source, in the one shape the rest of the app relies on."""

    provider: str
    external_id: str
    title: str
    authors: tuple = ()
    description: str = ''
    cover_url: str = ''
    year: int | None = None
    subjects: tuple = ()
    isbns: tuple = ()
    languages: tuple = ()
    publisher: str = ''
    license: str = ''
    is_textbook: bool = False
    access: str = ACCESS_INFO
    info_url: str = ''
    read_url: str = ''
    downloads: tuple = ()

    @property
    def id(self):
        return f'{self.provider}:{self.external_id}'

    @property
    def is_free(self):
        return self.access == ACCESS_OPEN

    def to_dict(self):
        data = asdict(self)
        data['id'] = self.id
        data['is_free'] = self.is_free
        return data
