import os
import stat
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import collect


class StaticCacheTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        environment = patch.dict(os.environ, {"XDG_CACHE_HOME": str(self.root)})
        environment.start()
        self.addCleanup(environment.stop)
        self.cache = self.root / collect.CACHE_DIR / collect.CACHE_FILE
        self.data = {"_cache_time": time.time(), "dmi": {"board_name": "Fixture"}}

    def test_private_cache_is_reused(self):
        with patch.object(collect, "collect_static_hardware", return_value=self.data) as probe:
            self.assertEqual(collect.get_static_hardware(), self.data)
            self.assertEqual(collect.get_static_hardware(), self.data)
        probe.assert_called_once()
        self.assertEqual(stat.S_IMODE(self.cache.parent.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(self.cache.stat().st_mode), 0o600)
        self.assertEqual(list(self.cache.parent.iterdir()), [self.cache])

    def test_cache_replaces_a_symlink_without_changing_its_target(self):
        self.cache.parent.mkdir(mode=0o700)
        unrelated = self.root / "unrelated.txt"
        unrelated.write_text("keep me")
        self.cache.symlink_to(unrelated)
        with patch.object(collect, "collect_static_hardware", return_value=self.data):
            self.assertEqual(collect.get_static_hardware(), self.data)
        self.assertEqual(unrelated.read_text(), "keep me")
        self.assertFalse(self.cache.is_symlink())

    def test_fifo_and_oversized_cache_are_ignored(self):
        self.cache.parent.mkdir(mode=0o700)
        os.mkfifo(self.cache, 0o600)
        with patch.object(collect, "collect_static_hardware", return_value=self.data) as probe:
            self.assertEqual(collect.get_static_hardware(), self.data)
            self.cache.write_bytes(b"x" * (collect.MAX_CACHE_BYTES + 1))
            self.assertEqual(collect.get_static_hardware(), self.data)
        self.assertEqual(probe.call_count, 2)
        self.assertLess(self.cache.stat().st_size, collect.MAX_CACHE_BYTES)

    def test_shared_cache_root_disables_disk_caching(self):
        self.root.chmod(0o777)
        with patch.object(collect, "collect_static_hardware", return_value=self.data):
            self.assertEqual(collect.get_static_hardware(), self.data)
        self.assertFalse(self.cache.parent.exists())
