import json
import os
import tempfile
import unittest
from unittest import mock

from brave_multi import store as store_module
from brave_multi.store import AppError, Store, clean

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20


class StoreTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.store = Store(self.root)

    def test_each_profile_has_its_own_folder(self):
        a, b = self.store.create(["A", " ", "B"], {"group": "G"})
        self.assertNotEqual(self.store.browser_dir(a), self.store.browser_dir(b))
        self.assertTrue(os.path.isdir(self.store.browser_dir(a)))
        self.assertEqual(self.store.get(b)["group"], "G")

    def test_survives_restart(self):
        a, = self.store.create(["Cửa hàng"])
        self.store.update([a], {"mark": "Chính", "pinned": True})
        again = Store(self.root).get(a)
        self.assertEqual((again["name"], again["mark"], again["pinned"]), ("Cửa hàng", "Chính", True))

    def test_bulk_create_is_all_or_nothing(self):
        with self.assertRaises(AppError):
            self.store.create(["A", "B"], {"proxy": "bad"})
        self.assertEqual(self.store.profiles, {})

    def test_trash_restore_purge_keep_data(self):
        a, b = self.store.create(["A", "B"])
        cookie = os.path.join(self.store.browser_dir(a), "cookie")
        open(cookie, "w").close()
        self.store.trash(a)
        self.assertNotIn(a, self.store.profiles)
        self.store.restore(a)
        self.assertTrue(os.path.exists(cookie))
        self.store.trash(a)
        self.store.purge(a)
        self.assertEqual(self.store.trashed(), [])
        self.assertIn(b, self.store.profiles)

    def test_unknown_ids_never_become_paths(self):
        for bad in ("..", "../x", "", None, ["x"]):
            for fn in (self.store.path, self.store.trash, self.store.restore, self.store.purge):
                with self.assertRaises(AppError):
                    fn(bad)

    def test_duplicate_copies_settings_not_accounts(self):
        a, = self.store.create(["A"], {"lang": "vi"})
        self.store.set_avatar(a, PNG)
        open(os.path.join(self.store.browser_dir(a), "cookie"), "w").close()
        b = self.store.duplicate(a)
        self.assertEqual(self.store.get(b)["lang"], "vi")
        self.assertTrue(self.store.avatar_version(b))
        self.assertEqual(os.listdir(self.store.browser_dir(b)), [])

    def test_avatar_must_be_an_image(self):
        a, = self.store.create(["A"])
        for bad in (b"<svg onload=x>", PNG + b"0" * store_module.MAX_AVATAR):
            with self.assertRaises(AppError):
                self.store.set_avatar(a, bad)

    def test_broken_profile_is_reported_and_left_alone(self):
        a, = self.store.create(["A"])
        path = self.store.path(a, "profile.json")
        with open(path, "w") as f:
            f.write("{broken")
        again = Store(self.root)
        self.assertEqual((again.profiles, len(again.broken)), ({}, 1))
        with open(path) as f:
            self.assertEqual(f.read(), "{broken")

    def test_failed_write_keeps_old_file(self):
        a, = self.store.create(["A"])
        with mock.patch.object(store_module.os, "replace", side_effect=OSError("x")):
            with self.assertRaises(AppError):
                self.store.update([a], {"name": "B"})
        with open(self.store.path(a, "profile.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["name"], "A")
        self.assertEqual(sorted(os.listdir(self.store.path(a))), ["browser", "profile.json"])


class CleanTest(unittest.TestCase):
    def test_accepts(self):
        self.assertEqual(clean({"proxy": "socks5://127.0.0.1:1080"})["proxy"], "socks5://127.0.0.1:1080")
        self.assertEqual(clean({"proxy": "example.com:80"})["proxy"], "http://example.com:80")
        self.assertEqual(clean({"proxy": "http://[::1]:80"})["proxy"], "http://[::1]:80")
        self.assertEqual(clean({"urls": ["example.com", ""]})["urls"], ["https://example.com"])

    def test_rejects(self):
        for bad in ({"proxy": "socks5://host"}, {"proxy": "ftp://a:1"}, {"proxy": "http://user:pw@a:1"},
                    {"proxy": "a:1 --flag"}, {"proxy": "a:99999"}, {"urls": ["file:///c:/x"]},
                    {"urls": ["javascript://x"]}, {"color": "red"}, {"lang": "--x"}, {"name": " "},
                    {"pinned": "yes"}, {"id": "x"}):
            with self.subTest(bad), self.assertRaises(AppError):
                clean(bad)
