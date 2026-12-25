import hashlib
import io
import json
import os
import struct
import tempfile
import unittest
import zipfile

from brave_multi.extensions import Extensions, extension_id
from brave_multi.store import AppError


def package(manifest=None, prefix="", **files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr(prefix + "manifest.json", json.dumps(manifest or {"manifest_version": 3, "name": "Demo", "version": "1"}))
        for name, data in files.items():
            z.writestr(prefix + name, data)
    return out.getvalue()


def field(number, data):
    def varint(n):
        out = b""
        while n > 127:
            out, n = out + bytes([n & 127 | 128]), n >> 7
        return out + bytes([n])
    return varint(number << 3 | 2) + varint(len(data)) + data


def crx(key, data, crx_id=None):
    signed = field(1, crx_id or hashlib.sha256(key).digest()[:16])
    header = field(2, field(1, b"other") + field(2, b"sig")) + field(2, field(1, key) + field(2, b"s" * 300)) + field(10000, signed)
    return b"Cr24" + struct.pack("<II", 3, len(header)) + header + data


class ExtensionsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ext = Extensions(tmp.name)

    def test_crx_keeps_store_id_and_drops_metadata(self):
        ext_id = self.ext.add(crx(b"key", package(**{"_metadata/x": "1", "i.png": "p"}, manifest={
            "name": "__MSG_appName__", "version": "2", "default_locale": "en", "icons": {"16": "i.png"}},
            **{"_locales/en/messages.json": '{"appname": {"message": "Real name"}}'})), True)
        self.assertEqual(ext_id, extension_id(b"key"))
        item, = self.ext.list()
        self.assertEqual((item["name"], item["icon"]), ("Real name", "i.png"))
        self.assertFalse(os.path.exists(os.path.join(self.ext.dirs()[0], "_metadata")))

    def test_zip_in_folder_gets_stable_id_on_update(self):
        first = self.ext.add(package(prefix="demo-1/"), True)
        second = self.ext.add(package({"name": "Demo", "version": "2"}, prefix="demo-2/"), True)
        self.assertEqual(first, second)
        self.assertEqual([e["version"] for e in self.ext.list()], ["2"])

    def test_no_replace_while_in_use(self):
        self.ext.add(package(), False)
        with self.assertRaises(AppError):
            self.ext.add(package(), False)
        self.assertEqual(len(self.ext.list()), 1)

    def test_disabled_and_remove(self):
        a = self.ext.add(package(), True)
        self.assertEqual(self.ext.dirs([a]), [])
        with self.assertRaises(AppError):
            self.ext.remove("..")
        self.ext.remove(a)
        self.assertEqual(self.ext.list(), [])

    def test_rejects_bad_packages(self):
        evil = package(**{"../../evil.txt": "x"})
        wrong_id = crx(b"key", package(), b"0" * 16)
        for bad in (b"", b"Cr24", b"Cr24" + b"\xff" * 40, b"PKxx", evil, wrong_id, package({"version": "1"}), package(["x"])):
            with self.subTest(bad[:12]), self.assertRaises(AppError):
                self.ext.add(bad, True)
        self.assertEqual(os.listdir(self.ext.dir), [])

    def test_icon_cannot_leave_folder(self):
        self.ext.add(package({"name": "D", "version": "1", "icons": {"16": "../info.json"}}), True)
        self.assertEqual(self.ext.list()[0]["icon"], "")
