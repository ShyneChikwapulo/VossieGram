import json
import logging
import sys

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

from config.logs import JsonFormatter, logging_config


def record(message, *args, exc_info=None):
    return logging.LogRecord('news.service', logging.WARNING, __file__, 1, message, args, exc_info)


class LogTests(SimpleTestCase):
    def test_a_record_becomes_one_line_of_json(self):
        line = JsonFormatter().format(record('fetch of %s failed\nretrying', 'devto'))
        self.assertNotIn('\n', line)
        entry = json.loads(line)
        self.assertEqual(
            (entry['level'], entry['logger'], entry['message']),
            ('WARNING', 'news.service', 'fetch of devto failed\nretrying'),
        )
        self.assertTrue(entry['time'].endswith('+00:00'))

    def test_a_traceback_stays_on_the_same_line(self):
        try:
            raise ValueError('boom')
        except ValueError:
            line = JsonFormatter().format(record('failed', exc_info=sys.exc_info()))
        self.assertNotIn('\n', line)
        self.assertIn('ValueError: boom', json.loads(line)['exception'])

    def test_the_format_is_chosen_by_name(self):
        for name, expected in ((None, 'text'), ('', 'text'), ('text', 'text'), ('json', 'json')):
            with self.subTest(name=name):
                config = logging_config(name, 'INFO')
                self.assertEqual(config['handlers']['console']['formatter'], expected)
                self.assertEqual(config['root']['level'], 'INFO')

    def test_an_unknown_format_is_refused(self):
        with self.assertRaises(ImproperlyConfigured):
            logging_config('xml', 'INFO')
