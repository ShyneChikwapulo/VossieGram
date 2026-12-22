from django.test import SimpleTestCase

from config.storages import storages_config


class StorageConfigTests(SimpleTestCase):
    def test_development_needs_no_collected_manifest(self):
        self.assertEqual(
            storages_config(False)['staticfiles']['BACKEND'],
            'django.contrib.staticfiles.storage.StaticFilesStorage',
        )

    def test_a_built_image_uses_hashed_and_compressed_files(self):
        self.assertEqual(
            storages_config(True)['staticfiles']['BACKEND'],
            'servestatic.storage.CompressedManifestStaticFilesStorage',
        )

    def test_uploads_stay_on_the_filesystem_either_way(self):
        for manifest in (False, True):
            with self.subTest(manifest=manifest):
                self.assertEqual(
                    storages_config(manifest)['default']['BACKEND'],
                    'django.core.files.storage.FileSystemStorage',
                )
