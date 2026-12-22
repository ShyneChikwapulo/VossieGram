from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

from config.redis_config import cache_config, channel_layers_config


class RedisConfigTests(SimpleTestCase):
    def test_without_a_url_everything_stays_in_memory(self):
        for url in (None, '', '   '):
            with self.subTest(url=url):
                self.assertEqual(cache_config(url)['BACKEND'], 'django.core.cache.backends.locmem.LocMemCache')
                self.assertEqual(channel_layers_config(url)['BACKEND'], 'channels.layers.InMemoryChannelLayer')

    def test_a_redis_url_is_shared_by_the_cache_and_the_channel_layer(self):
        for url in ('redis://cache.example:6379/0', 'rediss://cache.example:6379/0'):
            with self.subTest(url=url):
                cache = cache_config(url)
                self.assertEqual(cache['BACKEND'], 'django.core.cache.backends.redis.RedisCache')
                self.assertEqual(cache['LOCATION'], url)
                layer = channel_layers_config(url)
                self.assertEqual(layer['BACKEND'], 'channels_redis.core.RedisChannelLayer')
                self.assertEqual(layer['CONFIG']['hosts'], [url])

    def test_anything_else_is_refused_without_repeating_the_password(self):
        for build in (cache_config, channel_layers_config):
            for url in ('http://:hunter2@cache.example', 'hunter2'):
                with self.subTest(build=build.__name__, url=url):
                    with self.assertRaises(ImproperlyConfigured) as caught:
                        build(url)
                    self.assertNotIn('hunter2', str(caught.exception))
