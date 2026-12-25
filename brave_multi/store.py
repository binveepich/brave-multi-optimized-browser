"""Profile storage. Each profile is an independent folder:

workspace/profiles/<id>/
    profile.json    name, group, label, color, proxy, language...
    avatar          picture (optional)
    browser/        all Brave data of this profile
"""
import json
import os
import re
import shutil
import threading
import time
import uuid
from urllib.parse import urlsplit

from .i18n import tr


class AppError(Exception):
    """An error whose message can be shown to the user."""


DEFAULTS = {
    "name": "", "group": "", "mark": "", "note": "", "color": "#7c8cff", "emoji": "",
    "urls": [], "proxy": "", "lang": "", "ext_off": [], "pinned": False,
}
IMAGE_TYPES = ((b"\x89PNG\r\n\x1a\n", "image/png"), (b"\xff\xd8\xff", "image/jpeg"))
MAX_AVATAR = 2 * 1024 * 1024


def image_type(data):
    for magic, mime in IMAGE_TYPES:
        if data.startswith(magic):
            return mime
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise AppError(tr("Could not read {path}: {error}", path=path, error=e)) from e
    if not isinstance(data, dict):
        raise AppError(tr("Unexpected content in {path}", path=path))
    return data


def write_bytes(path, data):
    """Write a temporary file, then swap it in, so a power cut cannot corrupt the file."""
    tmp = f"{path}.{uuid.uuid4().hex[:8]}.tmp"
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except OSError as e:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise AppError(tr("Could not write {path}: {error}", path=path, error=e)) from e


def write_json(path, data):
    write_bytes(path, json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"))


def clean_urls(value):
    urls = []
    for raw in value:
        raw = str(raw).strip()
        if not raw:
            continue
        url = raw if "://" in raw else "https://" + raw
        try:
            parts = urlsplit(url)
            valid = parts.scheme in ("http", "https") and parts.hostname and not re.search(r"\s", url)
        except ValueError:
            valid = False
        if not valid:
            raise AppError(tr("Not a valid address: {value}", value=raw))
        urls.append(url)
    return urls


def clean_proxy(value):
    value = value.strip()
    if not value:
        return ""
    url = value if "://" in value else "http://" + value
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        host = port = None
    if not host or not port or parts.scheme not in ("http", "https", "socks4", "socks5"):
        raise AppError(tr("A proxy looks like socks5://server:port or http://server:port."))
    if parts.username or parts.password:
        raise AppError(tr("Leave the username and password out of the proxy field. "
                          "Brave asks for them when it connects (HTTP proxies)."))
    if not re.fullmatch(r"[A-Za-z0-9.:-]+", host) or parts.path not in ("", "/") or parts.query:
        raise AppError(tr("Not a valid proxy: {value}", value=value))
    return f"{parts.scheme}://{'[' + host + ']' if ':' in host else host}:{port}"


def clean(changes):
    """Check and normalize every value received from the interface."""
    out = {}
    for key, value in changes.items():
        default = DEFAULTS.get(key)
        if key not in DEFAULTS or type(value) is not type(default):
            raise AppError(tr("Not a valid field: {field}", field=key))
        if key == "urls":
            value = clean_urls(value)
        elif key == "proxy":
            value = clean_proxy(value)
        elif key == "ext_off":
            value = [str(v) for v in value]
        elif isinstance(value, str):
            value = value.strip()[:2000 if key == "note" else 80]
        if key == "name" and not value:
            raise AppError(tr("The profile name cannot be empty."))
        if key == "color" and not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise AppError(tr("Not a valid color."))
        if key == "lang" and value and not re.fullmatch(r"[a-z]{2,3}(-[A-Z]{2})?", value):
            raise AppError(tr("A language looks like vi, en-US..."))
        out[key] = value
    return out


class Store:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        self.profiles_dir = os.path.join(self.root, "profiles")
        self.trash_dir = os.path.join(self.root, "trash")
        os.makedirs(self.profiles_dir, exist_ok=True)
        os.makedirs(self.trash_dir, exist_ok=True)
        self.lock = threading.RLock()
        self.broken = []
        self.profiles = {p["id"]: p for p in self._load(self.profiles_dir)}

    def _load(self, folder):
        for pid in os.listdir(folder):
            meta = os.path.join(folder, pid, "profile.json")
            if not os.path.isfile(meta):
                continue
            try:
                yield {**DEFAULTS, "created": 0, "last_opened": 0, **read_json(meta), "id": pid}
            except AppError as e:
                self.broken.append(str(e))

    # --- Paths ---
    def get(self, pid):
        try:
            return self.profiles[pid]
        except (KeyError, TypeError):
            raise AppError(tr("The profile no longer exists.")) from None

    def path(self, pid, *parts):
        self.get(pid)  # only build paths from known IDs
        return os.path.join(self.profiles_dir, pid, *parts)

    def browser_dir(self, pid):
        return self.path(pid, "browser")

    def _save(self, profile):
        data = {k: v for k, v in profile.items() if k != "id"}
        write_json(os.path.join(self.profiles_dir, profile["id"], "profile.json"), data)
        self.profiles[profile["id"]] = profile

    # --- Changes ---
    def create(self, names, fields=None):
        names = [n for n in (str(n).strip() for n in names) if n]
        if not names:
            raise AppError(tr("The profile name cannot be empty."))
        items = [clean({**(fields or {}), "name": n}) for n in names]
        with self.lock:
            ids = []
            for item in items:
                pid = uuid.uuid4().hex[:12]
                os.makedirs(os.path.join(self.profiles_dir, pid, "browser"))
                self._save({**DEFAULTS, **item, "id": pid, "created": time.time(), "last_opened": 0})
                ids.append(pid)
            return ids

    def update(self, ids, changes):
        changes = clean(changes)
        with self.lock:
            for profile in [self.get(i) for i in ids]:
                self._save({**profile, **changes})

    def touch(self, pid):
        with self.lock:
            self._save({**self.get(pid), "last_opened": time.time()})

    def duplicate(self, pid):
        """Copy the settings and picture. Cookies and accounts are not copied."""
        with self.lock:
            src = self.get(pid)
            new, = self.create([src["name"][:70] + tr(" (copy)")],
                               {k: src[k] for k in DEFAULTS if k not in ("name", "pinned")})
            if os.path.exists(self.path(pid, "avatar")):
                shutil.copyfile(self.path(pid, "avatar"), self.path(new, "avatar"))
            return new

    # --- Pictures ---
    def set_avatar(self, pid, data):
        path = self.path(pid, "avatar")
        if data is None:
            if os.path.exists(path):
                os.remove(path)
            return
        if len(data) > MAX_AVATAR or not image_type(data):
            raise AppError(tr("The picture must be a PNG, JPEG or WebP smaller than 2 MB."))
        write_bytes(path, data)

    def avatar_version(self, pid):
        try:
            return os.stat(self.path(pid, "avatar")).st_mtime_ns
        except OSError:
            return 0

    # --- Trash ---
    def _move(self, src, dst):
        try:
            os.rename(src, dst)
        except OSError as e:
            raise AppError(tr("Could not move the data; Brave may still be closing: {error}", error=e)) from e

    def trash(self, pid):
        with self.lock:
            self._move(self.path(pid), os.path.join(self.trash_dir, pid))
            del self.profiles[pid]

    def trashed(self):
        return sorted(self._load(self.trash_dir), key=lambda p: p["name"].casefold())

    def _trashed_path(self, pid):
        if pid not in [p["id"] for p in self.trashed()]:
            raise AppError(tr("The profile is not in the Trash."))
        return os.path.join(self.trash_dir, pid)

    def restore(self, pid):
        with self.lock:
            src = self._trashed_path(pid)
            self._move(src, os.path.join(self.profiles_dir, pid))
            self.profiles.update({p["id"]: p for p in self._load(self.profiles_dir) if p["id"] == pid})

    def purge(self, pid):
        with self.lock:
            try:
                shutil.rmtree(self._trashed_path(pid))
            except OSError as e:
                raise AppError(tr("Could not delete everything: {error}", error=e)) from e
