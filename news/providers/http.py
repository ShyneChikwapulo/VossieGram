import requests
from django.conf import settings

from .base import ProviderError


def user_agent():
    contact = settings.NEWS_CONTACT_EMAIL
    return f'VossieGram ({contact})' if contact else 'VossieGram'


def get_json(url, params=None, accept='application/json'):
    """GET a URL and return its decoded JSON, raising ProviderError on any failure."""
    try:
        response = requests.get(
            url,
            params=params,
            headers={'User-Agent': user_agent(), 'Accept': accept},
            timeout=settings.NEWS_HTTP_TIMEOUT,
        )
        response.raise_for_status()
        return response.json()
    except (requests.RequestException, ValueError) as error:
        # Keep the message free of the URL: some sources take API keys as query parameters.
        raise ProviderError(f'request failed ({type(error).__name__})') from error


MAX_RESPONSE_BYTES = 5_000_000
CHUNK_SIZE = 64 * 1024


def get_content(url, accept='*/*', max_bytes=MAX_RESPONSE_BYTES):
    """GET a URL and return its body as bytes, raising ProviderError on any failure.

    The body is read in chunks and refused once it passes `max_bytes`, so a misbehaving source
    cannot fill memory. As in get_json(), error messages never contain the URL.
    """
    try:
        with requests.get(
            url,
            headers={'User-Agent': user_agent(), 'Accept': accept},
            timeout=settings.NEWS_HTTP_TIMEOUT,
            stream=True,
        ) as response:
            response.raise_for_status()
            chunks, size = [], 0
            for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                size += len(chunk)
                if size > max_bytes:
                    raise ProviderError('response too large')
                chunks.append(chunk)
            return b''.join(chunks)
    except (requests.RequestException, ValueError) as error:
        raise ProviderError(f'request failed ({type(error).__name__})') from error
