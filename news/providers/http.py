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
