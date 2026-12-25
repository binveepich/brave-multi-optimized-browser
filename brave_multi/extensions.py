"""Shared extensions.

The code of an extension is stored once; its data (logins, settings) stays separate
in each profile, because Brave keeps it in the data folder.
"""
import base64
import hashlib
import io
import json
import os
import re
import shutil
import struct
import urllib.request
import uuid
import zipfile

from .i18n import tr
from .store import AppError, read_json, write_json

MAX_UNPACKED = 500 * 1024 * 1024
MAX_PACKAGE = 200 * 1024 * 1024
STORE_URL = ("https://clients2.google.com/service/update2/crx?response=redirect"
             "&acceptformat=crx2,crx3&prodversion={version}&x=id%3D{id}%26uc")


def extension_id(key):
    """Chromium's ID: the first 16 bytes of the SHA-256, written with the letters a-p."""
    digest = hashlib.sha256(key).hexdigest()[:32]
    return "".join(chr(ord("a") + int(c, 16)) for c in digest)


def _fields(data):
    """Read the byte fields of a protobuf message."""
    pos = 0

    def varint():
        nonlocal pos
        value = shift = 0
        while True:
            byte = data[pos]
            pos += 1
            value |= (byte & 0x7F) << shift
            if byte < 0x80:
                return value
            shift += 7

    while pos < len(data):
        tag = varint()
        if tag & 7 != 2:
            raise ValueError("unsupported field type")
        size = varint()
        if pos + size > len(data):
            raise ValueError("truncated data")
        yield tag >> 3, data[pos:pos + size]
        pos += size


def split_crx(data):
    """Split a .crx file into (public key, zip part)."""
    try:
        version, size = struct.unpack_from("<II", data, 4)
        if version != 3:
            raise ValueError(f"CRX version {version}")
        header = list(_fields(data[12:12 + size]))
        signed = next(v for n, v in header if n == 10000)
        crx_id = next(v for n, v in _fields(signed) if n == 1)
        keys = [v for n, proof in header if n in (2, 3) for m, v in _fields(proof) if m == 1]
        key = next(k for k in keys if hashlib.sha256(k).digest()[:16] == crx_id)
    except (ValueError, IndexError, StopIteration, struct.error) as e:
        raise AppError(tr("Not a valid .crx file: {error}", error=e)) from e
    return key, data[12 + size:]


def _message(folder, manifest, text):
    """Extension names are often __MSG_x__, to be looked up in _locales."""
    m = re.fullmatch(r"__MSG_(\w+)__", str(text))
    if not m:
        return str(text)
    path = os.path.join(folder, "_locales", str(manifest.get("default_locale", "en")), "messages.json")
    try:
        with open(path, encoding="utf-8-sig") as f:
            messages = {k.lower(): v for k, v in json.load(f).items()}
        return messages[m[1].lower()]["message"]
    except (OSError, ValueError, KeyError, TypeError):
        return m[1]


class Extensions:
    def __init__(self, root):
        self.dir = os.path.join(root, "extensions")
        os.makedirs(self.dir, exist_ok=True)

    def list(self):
        items = []
        for ext_id in os.listdir(self.dir):
            info = os.path.join(self.dir, ext_id, "info.json")
            if os.path.isfile(info):
                items.append({**read_json(info), "id": ext_id})
        return sorted(items, key=lambda e: e["name"].casefold())

    def dirs(self, disabled=()):
        return [os.path.join(self.dir, e["id"], "files") for e in self.list() if e["id"] not in disabled]

    def icon(self, ext_id):
        item = next((e for e in self.list() if e["id"] == ext_id), None)
        return os.path.join(self.dir, ext_id, "files", item["icon"]) if item and item["icon"] else None

    def add_from_store(self, link, version, may_replace):
        m = re.search(r"(?<![a-z])[a-p]{32}(?![a-z])", link)
        if not m:
            raise AppError(tr("Paste the link of an extension on the Chrome Web Store."))
        url = STORE_URL.format(version=version or "150.0.0.0", id=m[0])
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                data = r.read(MAX_PACKAGE + 1)
        except OSError as e:
            raise AppError(tr("Could not download the extension: {error}", error=e)) from e
        if not data:
            raise AppError(tr("The store has no package for this extension."))
        return self.add(data, may_replace, expected=m[0], source="store")

    def add(self, data, may_replace, expected=None, source="file"):
        if len(data) > MAX_PACKAGE:
            raise AppError(tr("The extension package is too large."))
        key = None
        if data[:4] == b"Cr24":
            key, data = split_crx(data)
        elif expected:
            raise AppError(tr("The store returned something that is not an extension."))
        work = os.path.join(self.dir, f".new-{uuid.uuid4().hex[:8]}")
        try:
            files = os.path.join(work, "files")
            self._unpack(data, files)
            info = self._prepare(files, key)
            ext_id = info.pop("id")
            if expected and ext_id != expected:
                raise AppError(tr("The downloaded extension does not have the requested ID."))
            target = os.path.join(self.dir, ext_id)
            if os.path.exists(target):
                if not may_replace:
                    raise AppError(tr("This extension is already added. Close all profiles to update it."))
                shutil.rmtree(target)
            write_json(os.path.join(work, "info.json"), {**info, "source": source})
            os.rename(work, target)
            return ext_id
        except OSError as e:
            raise AppError(tr("Could not install the extension: {error}", error=e)) from e
        finally:
            shutil.rmtree(work, ignore_errors=True)

    @staticmethod
    def _unpack(data, target):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                entries = [i for i in z.infolist() if not i.is_dir()]
                manifests = [i.filename for i in entries if i.filename.split("/")[-1] == "manifest.json"]
                if not manifests:
                    raise AppError(tr("There is no manifest.json, so this is not an extension."))
                # A .zip file often wraps the extension in a folder.
                prefix = min(manifests, key=lambda n: n.count("/"))[:-len("manifest.json")]
                if sum(i.file_size for i in entries) > MAX_UNPACKED:
                    raise AppError(tr("The extension is too large once unpacked."))
                root = os.path.realpath(target)
                for item in entries:
                    if not item.filename.startswith(prefix):
                        continue
                    path = os.path.realpath(os.path.join(root, item.filename[len(prefix):]))
                    if os.path.commonpath([root, path]) != root:
                        raise AppError(tr("The extension package contains an unsafe path."))
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    with z.open(item) as src, open(path, "wb") as dst:
                        shutil.copyfileobj(src, dst)
        except (zipfile.BadZipFile, ValueError, RuntimeError, NotImplementedError) as e:
            raise AppError(tr("Could not unpack the extension: {error}", error=e)) from e

    @staticmethod
    def _prepare(files, key):
        # Chromium refuses to load a folder with _metadata (the store's signature).
        shutil.rmtree(os.path.join(files, "_metadata"), ignore_errors=True)
        path = os.path.join(files, "manifest.json")
        try:
            with open(path, encoding="utf-8-sig") as f:
                manifest = json.load(f)
            name = _message(files, manifest, manifest["name"])
            version = str(manifest["version"])
            if key is None and manifest.get("key"):
                key = base64.b64decode(manifest["key"])
        except (ValueError, KeyError, TypeError) as e:
            raise AppError(tr("Not a valid manifest.json: {error}", error=e)) from e
        # A fixed key keeps the ID, so extension data survives updates and moving the folder.
        key = key or f"brave-multi:{name}".encode("utf-8")
        manifest["key"] = base64.b64encode(key).decode("ascii")
        write_json(path, manifest)

        icon, icons = "", manifest.get("icons")
        if isinstance(icons, dict):
            for _, value in sorted(icons.items(), key=lambda i: -int(i[0]) if i[0].isdigit() else 0):
                full = os.path.realpath(os.path.join(files, str(value).lstrip("/")))
                if os.path.isfile(full) and os.path.commonpath([os.path.realpath(files), full]) == os.path.realpath(files):
                    icon = os.path.relpath(full, os.path.realpath(files))
                    break
        return {"id": extension_id(key), "name": name[:80], "version": version, "icon": icon}

    def remove(self, ext_id):
        if ext_id not in {e["id"] for e in self.list()}:
            raise AppError(tr("The extension no longer exists."))
        try:
            shutil.rmtree(os.path.join(self.dir, ext_id))
        except OSError as e:
            raise AppError(tr("Could not remove the extension: {error}", error=e)) from e
