import warnings

from django.core.cache import cache
from django.core.cache.backends.base import CacheKeyWarning
from django.test import SimpleTestCase

from core.cache import safe_cache_key


class SafeCacheKeyTests(SimpleTestCase):
    def test_short_keys_keep_the_standard_cache_key_format(self):
        self.assertEqual(
            safe_cache_key("cms:page:home", "cbe", 1),
            "cbe:1:cms:page:home",
        )

    def test_long_keys_are_hashed_below_the_memcached_limit(self):
        key = "slug_redirect_" + "t" * 300

        safe_key = safe_cache_key(key, "cbe", 1)

        self.assertLessEqual(len(safe_key.encode("utf-8")), 250)
        self.assertEqual(safe_key, safe_cache_key(key, "cbe", 1))
        self.assertNotEqual(safe_key, safe_cache_key(key + "x", "cbe", 1))

    def test_cache_accepts_long_keys_without_cache_key_warning(self):
        key = "slug_redirect_" + "t" * 300
        with warnings.catch_warnings():
            warnings.simplefilter("error", CacheKeyWarning)
            cache.set(key, "redirect", timeout=60)

        self.assertEqual(cache.get(key), "redirect")
