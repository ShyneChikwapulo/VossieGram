import shutil
import tempfile
from pathlib import Path

from django.test import SimpleTestCase, override_settings


class MediaServingTests(SimpleTestCase):
    def setUp(self):
        parent = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, parent, ignore_errors=True)
        (parent / 'media').mkdir()
        (parent / 'media' / 'photo.txt').write_text('a photo')
        (parent / 'secret.txt').write_text('not an upload')
        overrides = override_settings(MEDIA_ROOT=str(parent / 'media'), DEBUG=False)
        overrides.enable()
        self.addCleanup(overrides.disable)

    @override_settings(SERVE_MEDIA=False)
    def test_uploads_are_not_served_unless_asked_for(self):
        self.assertEqual(self.client.get('/media/photo.txt').status_code, 404)

    @override_settings(SERVE_MEDIA=True)
    def test_uploads_are_served_when_asked_for(self):
        response = self.client.get('/media/photo.txt')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b''.join(response), b'a photo')

    @override_settings(SERVE_MEDIA=True)
    def test_nothing_outside_the_upload_folder_can_be_read(self):
        for path in ('/media/../secret.txt', '/media/%2e%2e/secret.txt'):
            with self.subTest(path=path):
                self.assertIn(self.client.get(path).status_code, (400, 404))
