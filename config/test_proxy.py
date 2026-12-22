from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, TestCase, override_settings

from config.proxy import client_address, secure_proxy_header, trusted_proxy_count

# What arrives behind CloudFront and a load balancer: a forged entry, the visitor, the edge server.
CHAIN = '6.6.6.6, 203.0.113.7, 130.176.0.1'
PROXY = '10.0.0.5'


class ProxyRuleTests(SimpleTestCase):
    def test_with_no_trusted_proxy_the_header_is_ignored(self):
        self.assertEqual(client_address(PROXY, CHAIN, 0), PROXY)

    def test_the_address_added_by_the_outermost_trusted_proxy_is_used(self):
        self.assertEqual(client_address(PROXY, CHAIN, 1), '130.176.0.1')
        self.assertEqual(client_address(PROXY, CHAIN, 2), '203.0.113.7')
        self.assertEqual(client_address(PROXY, '2001:db8::1', 1), '2001:db8::1')

    def test_a_short_or_garbled_header_falls_back_to_the_connection(self):
        for header in (None, '', '203.0.113.7', 'nonsense, 130.176.0.1'):
            with self.subTest(header=header):
                self.assertEqual(client_address(PROXY, header, 2), PROXY)

    def test_the_proxy_count_is_a_whole_number(self):
        self.assertEqual((trusted_proxy_count(None), trusted_proxy_count(''), trusted_proxy_count('2')), (0, 0, 2))
        for value in ('-1', 'two', '1.5'):
            with self.subTest(value=value):
                with self.assertRaises(ImproperlyConfigured):
                    trusted_proxy_count(value)

    def test_the_header_that_says_the_visitor_used_https(self):
        self.assertIsNone(secure_proxy_header(''))
        self.assertIsNone(secure_proxy_header(None))
        self.assertEqual(
            secure_proxy_header('CloudFront-Forwarded-Proto'), ('HTTP_CLOUDFRONT_FORWARDED_PROTO', 'https'),
        )


class ClientAddressRequestTests(TestCase):
    def address_seen(self):
        response = self.client.get('/login-or-register', HTTP_X_FORWARDED_FOR=CHAIN, REMOTE_ADDR=PROXY)
        return response.wsgi_request.META['REMOTE_ADDR']

    @override_settings(TRUSTED_PROXY_COUNT=2)
    def test_requests_carry_the_visitors_address(self):
        self.assertEqual(self.address_seen(), '203.0.113.7')

    @override_settings(TRUSTED_PROXY_COUNT=0)
    def test_nothing_changes_without_a_trusted_proxy(self):
        self.assertEqual(self.address_seen(), PROXY)
