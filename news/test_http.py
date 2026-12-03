from unittest import mock

import requests
from django.test import SimpleTestCase, override_settings

from news.providers.base import ProviderError
from news.providers.http import get_json, user_agent


def fake_response(payload=None, status_error=None, json_error=None):
    response = mock.Mock()
    response.json.return_value = payload
    response.json.side_effect = json_error
    response.raise_for_status.side_effect = status_error
    return response


@override_settings(NEWS_CONTACT_EMAIL='', NEWS_HTTP_TIMEOUT=3.5)
class GetJsonTests(SimpleTestCase):
    def patched_get(self, **kwargs):
        return mock.patch('news.providers.http.requests.get', **kwargs)

    def test_it_returns_the_decoded_json(self):
        with self.patched_get(return_value=fake_response({'a': 1})) as get:
            self.assertEqual(get_json('https://example.com/x', {'page': 2}), {'a': 1})
        get.assert_called_once()
        args, kwargs = get.call_args
        self.assertEqual(args, ('https://example.com/x',))
        self.assertEqual(kwargs['params'], {'page': 2})
        self.assertEqual(kwargs['timeout'], 3.5)

    def test_it_asks_for_json_by_default_and_can_ask_for_another_type(self):
        with self.patched_get(return_value=fake_response([])) as get:
            get_json('https://example.com/x')
            get_json('https://example.com/x', accept='application/vnd.example+json')
        first, second = (call.kwargs['headers'] for call in get.call_args_list)
        self.assertEqual(first['Accept'], 'application/json')
        self.assertEqual(second['Accept'], 'application/vnd.example+json')
        self.assertEqual(first['User-Agent'], 'VossieGram')

    def test_the_user_agent_names_the_contact_when_one_is_set(self):
        with override_settings(NEWS_CONTACT_EMAIL='team@example.com'):
            self.assertEqual(user_agent(), 'VossieGram (team@example.com)')
        self.assertEqual(user_agent(), 'VossieGram')

    def test_network_problems_become_provider_errors(self):
        for error in (requests.ConnectionError(), requests.Timeout()):
            with self.subTest(error=type(error).__name__):
                with self.patched_get(side_effect=error):
                    with self.assertRaises(ProviderError):
                        get_json('https://example.com/x')

    def test_http_error_statuses_become_provider_errors(self):
        failing = fake_response(status_error=requests.HTTPError('429 Too Many Requests'))
        with self.patched_get(return_value=failing):
            with self.assertRaises(ProviderError):
                get_json('https://example.com/x')

    def test_a_body_that_is_not_json_becomes_a_provider_error(self):
        broken = fake_response(json_error=ValueError('not json'))
        with self.patched_get(return_value=broken):
            with self.assertRaises(ProviderError):
                get_json('https://example.com/x')

    def test_the_error_message_never_contains_the_url(self):
        url = 'https://secret.example/feed?key=hunter2'
        with self.patched_get(side_effect=requests.ConnectionError(f'could not reach {url}')):
            with self.assertRaises(ProviderError) as caught:
                get_json(url)
        self.assertNotIn('secret', str(caught.exception))
        self.assertNotIn('hunter2', str(caught.exception))
