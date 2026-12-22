import shutil
import tempfile
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.test import SimpleTestCase, override_settings

from config.storages import storages_config


class StaticFileTests(SimpleTestCase):
    def test_collected_files_are_served_with_debug_off(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        Path(root, 'probe.txt').write_text('hello')
        with override_settings(STATIC_ROOT=root, DEBUG=False):
            response = self.client.get('/static/probe.txt')
            self.assertEqual(response.status_code, 200)
            self.assertEqual(b''.join(response), b'hello')

    def test_static_files_are_handled_right_after_the_security_headers(self):
        middleware = settings.MIDDLEWARE
        self.assertEqual(
            middleware.index('servestatic.middleware.ServeStaticMiddleware'),
            middleware.index('django.middleware.security.SecurityMiddleware') + 1,
        )

    def test_every_asset_reference_resolves_when_built(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        with override_settings(STATIC_ROOT=root, STORAGES=storages_config(True)):
            call_command('collectstatic', interactive=False, verbosity=0)
