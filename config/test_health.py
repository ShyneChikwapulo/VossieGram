from unittest import mock

from django.db import OperationalError
from django.test import TestCase

from main.tests import make_user


class HealthTests(TestCase):
    def test_healthz_says_the_process_is_up(self):
        response = self.client.get('/healthz')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'status': 'ok'})

    def test_healthz_answers_whatever_host_name_the_caller_used(self):
        # A load balancer calls a container by its private address.
        self.assertEqual(self.client.get('/healthz', HTTP_HOST='10.0.1.5').status_code, 200)

    def test_healthz_touches_no_database_even_with_a_session(self):
        self.client.force_login(make_user('alice'))
        with self.assertNumQueries(0):
            self.assertEqual(self.client.get('/healthz').status_code, 200)

    def test_healthz_is_read_only(self):
        self.assertEqual(self.client.post('/healthz').status_code, 405)


class ReadinessTests(TestCase):
    def test_everything_reachable(self):
        response = self.client.get('/readyz', HTTP_HOST='10.0.1.5')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'status': 'ok', 'checks': {'database': 'ok', 'cache': 'ok'}})

    def assert_unavailable(self, target, broken):
        with mock.patch(target, side_effect=OperationalError('password=hunter2')):
            with self.assertLogs('config.health', 'ERROR'):
                response = self.client.get('/readyz')
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()['status'], 'unavailable')
        self.assertEqual(response.json()['checks'][broken], 'error')
        self.assertNotIn(b'hunter2', response.content)

    def test_an_unreachable_database_is_reported_without_details(self):
        self.assert_unavailable('django.db.connection.cursor', 'database')

    def test_an_unreachable_cache_is_reported_without_details(self):
        self.assert_unavailable('django.core.cache.cache.set', 'cache')

    def test_readyz_is_read_only(self):
        self.assertEqual(self.client.post('/readyz').status_code, 405)
