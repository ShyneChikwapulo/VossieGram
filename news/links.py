"""Recognising the same link when it arrives from different places."""
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

TRACKING_PREFIXES = ('utm_',)
TRACKING_PARAMS = {
    'fbclid', 'gclid', 'dclid', 'msclkid', 'yclid', 'igshid', 'mc_cid', 'mc_eid',
    '_hsenc', '_hsmi', 'ref_src',
}
DEFAULT_PORTS = {'http': 80, 'https': 443}


def _is_tracking(name):
    name = name.lower()
    return name in TRACKING_PARAMS or name.startswith(TRACKING_PREFIXES)


def canonical_url(url):
    """The one form of a link used to tell whether two articles are the same page.

    Lower-cases the host, drops `www.`, credentials, default ports, the fragment, tracking
    parameters and a trailing slash, sorts the remaining parameters, and treats http and https
    as the same page. Raises ValueError for anything that is not an http(s) URL with a host.
    """
    parts = urlsplit((url or '').strip())
    scheme = parts.scheme.lower()
    if scheme not in DEFAULT_PORTS:
        raise ValueError('Only http and https links are supported.')

    host = parts.hostname
    if not host:
        raise ValueError('The link has no host.')
    if host.startswith('www.') and host.count('.') >= 2:
        host = host[4:]
    if ':' in host:  # an IPv6 address needs its brackets back
        host = f'[{host}]'

    port = parts.port  # raises ValueError for a malformed port
    netloc = host if port in (None, DEFAULT_PORTS[scheme]) else f'{host}:{port}'

    path = parts.path.rstrip('/') or '/'

    pairs = [
        (name, value)
        for name, value in parse_qsl(parts.query, keep_blank_values=True)
        if not _is_tracking(name)
    ]
    query = urlencode(sorted(pairs, key=lambda pair: pair[0]))  # a stable sort keeps repeated names in order

    return urlunsplit(('https', netloc, path, query, ''))
