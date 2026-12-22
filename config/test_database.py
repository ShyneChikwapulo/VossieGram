from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

from config.database import database_config

BASE = Path('/srv/app')


class DatabaseConfigTests(SimpleTestCase):
    def test_without_a_url_it_is_the_local_sqlite_file(self):
        for url in (None, '', '   '):
            with self.subTest(url=url):
                config = database_config(url, BASE)
                self.assertEqual(config['ENGINE'], 'django.db.backends.sqlite3')
                self.assertEqual(config['NAME'], BASE / 'db.sqlite3')

    def test_a_postgres_url_is_read_into_its_parts(self):
        for scheme in ('postgres', 'postgresql'):
            with self.subTest(scheme=scheme):
                config = database_config(f'{scheme}://app:secret@db.example:5433/vossiegram', BASE)
                self.assertEqual(config['ENGINE'], 'django.db.backends.postgresql')
                self.assertEqual(
                    (config['NAME'], config['USER'], config['PASSWORD'], config['HOST'], config['PORT']),
                    ('vossiegram', 'app', 'secret', 'db.example', 5433),
                )

    def test_special_characters_in_the_password_are_decoded(self):
        config = database_config('postgres://app:p%40ss%2Fword@db:5432/vossiegram', BASE)
        self.assertEqual(config['PASSWORD'], 'p@ss/word')

    def test_tls_options_are_passed_to_the_driver(self):
        config = database_config('postgres://app:secret@db:5432/vossiegram?sslmode=require', BASE)
        self.assertEqual(config['OPTIONS']['sslmode'], 'require')

    def test_connections_are_not_kept_open(self):
        # Django advises against persistent connections under ASGI, which is how the app is served.
        config = database_config('postgres://app:secret@db:5432/vossiegram', BASE)
        self.assertEqual(config['CONN_MAX_AGE'], 0)

    def test_anything_else_is_refused_without_repeating_the_password(self):
        for url in ('mysql://app:hunter2@db/vossiegram', 'hunter2'):
            with self.subTest(url=url):
                with self.assertRaises(ImproperlyConfigured) as caught:
                    database_config(url, BASE)
                self.assertNotIn('hunter2', str(caught.exception))
