import contextlib
import hashlib
import io
import os
import pathlib
import tempfile
import unittest
import zipfile
from unittest import mock

from brave_multi import fetch


class FetchTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = os.path.join(tmp.name, "base")
        os.makedirs(self.base)
        self.zip = pathlib.Path(tmp.name, "b.zip")

    def install(self, content="new", name="brave.exe", digest=None):
        with zipfile.ZipFile(self.zip, "w") as z:
            z.writestr(name, content)
        digest = digest or hashlib.sha256(self.zip.read_bytes()).hexdigest()
        with contextlib.redirect_stdout(io.StringIO()):
            fetch.install(self.base, self.zip.as_uri(), digest)

    def current(self):
        self.assertEqual(os.listdir(self.base), ["app"])
        return pathlib.Path(self.base, "app", "brave.exe").read_text()

    def test_install_and_update(self):
        self.install("one")
        self.assertEqual(self.current(), "one")
        self.install("two")
        self.assertEqual(self.current(), "two")

    def test_failures_keep_current_version(self):
        self.install("one")
        for kw in ({"digest": "0" * 64}, {"name": "other.exe"}):
            with self.assertRaises(RuntimeError):
                self.install("bad", **kw)
            self.assertEqual(self.current(), "one")

    def test_running_browser_blocks_update(self):
        self.install("one")
        with mock.patch.object(fetch.os, "rename", side_effect=PermissionError):
            with self.assertRaises(RuntimeError):
                self.install("two")
        self.assertEqual(self.current(), "one")
