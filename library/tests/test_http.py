from unittest import mock

import requests
from django.test import SimpleTestCase, override_settings

from library.providers.http import ProviderError, get_json, user_agent

PATCH_GET = 'library.providers.http.requests.get'


def fake_response(payload=None, error=None, bad_json=False):
    response = mock.Mock()
    if error:
        response.raise_for_status.side_effect = error
    if bad_json:
        response.json.side_effect = ValueError('not json')
    else:
        response.json.return_value = payload
    return response


class HttpClientTests(SimpleTestCase):
    @override_settings(BOOKS_CONTACT_EMAIL='dev@example.org')
    def test_user_agent_identifies_the_app_and_contact(self):
        self.assertEqual(user_agent(), 'VossieGram (dev@example.org)')

    @override_settings(BOOKS_CONTACT_EMAIL='')
    def test_user_agent_without_a_contact_is_just_the_app_name(self):
        self.assertEqual(user_agent(), 'VossieGram')

    @override_settings(BOOKS_CONTACT_EMAIL='dev@example.org', BOOKS_HTTP_TIMEOUT=3)
    def test_get_json_sends_params_identity_and_a_timeout(self):
        with mock.patch(PATCH_GET, return_value=fake_response({'ok': True})) as fake_get:
            data = get_json('https://example.org/api', {'q': 'x'})
        self.assertEqual(data, {'ok': True})
        kwargs = fake_get.call_args.kwargs
        self.assertEqual(kwargs['params'], {'q': 'x'})
        self.assertEqual(kwargs['timeout'], 3)
        self.assertEqual(kwargs['headers']['User-Agent'], 'VossieGram (dev@example.org)')

    def test_every_kind_of_failure_becomes_a_provider_error_without_the_url(self):
        failures = [
            {'return_value': fake_response(error=requests.HTTPError('503'))},
            {'return_value': fake_response(bad_json=True)},
            {'side_effect': requests.ConnectionError()},
            {'side_effect': requests.Timeout()},
        ]
        for failure in failures:
            with self.subTest(failure=failure):
                with mock.patch(PATCH_GET, **failure):
                    with self.assertRaises(ProviderError) as caught:
                        get_json('https://example.org/api?key=secret')
                self.assertNotIn('secret', str(caught.exception))
                self.assertNotIn('example.org', str(caught.exception))
