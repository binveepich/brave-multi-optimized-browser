"""Local server for the interface. Only listens on 127.0.0.1 and needs a secret made on every start."""
import base64
import binascii
import hmac
import json
import os
import secrets
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from . import browser
from .extensions import MAX_PACKAGE
from .i18n import LANGUAGES, tr
from .performance import Performance, free_ram_gb, low_memory
from .store import AppError, image_type

UI_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui")
UI_FILES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
            "/style.css": ("style.css", "text/css"), "/icon.svg": ("icon.svg", "image/svg+xml"),
            **{f"/{code}.json": (f"{code}.json", "application/json") for code in LANGUAGES[1:]}}
MAX_JSON = 4 * 1024 * 1024
START_SECONDS = 15  # a crash within this time counts as failing to start


class Api:
    """Each do_* method is an action the interface can call with POST /api/<name>."""

    def __init__(self, store, brave, extensions):
        self.store, self.brave, self.extensions = store, brave, extensions
        self.performance = Performance(store.root)
        self.crashed = set()

    def running(self):
        return [p for p in list(self.store.profiles) if browser.find_pid(self.store.browser_dir(p))]

    def state(self):
        running = set(self.running())
        return {
            "profiles": [{**p, "running": p["id"] in running, "avatar": self.store.avatar_version(p["id"])}
                         for p in list(self.store.profiles.values())],
            "extensions": self.extensions.list(),
            "trash": [{"id": p["id"], "name": p["name"], "color": p["color"], "emoji": p["emoji"]}
                      for p in self.store.trashed()],
            "brave": self.brave.version,
            "warnings": self.store.broken,
            "performance": self.performance.info(),
            "crashed": sorted(self.crashed & set(self.store.profiles)),
        }

    def _stopped(self, pid):
        if browser.find_pid(self.store.browser_dir(pid)):
            raise AppError(tr("Close the profile “{name}” before deleting it.", name=self.store.get(pid)["name"]))

    def do_create(self, names, fields):
        return self.store.create(names, fields)

    def do_update(self, ids, changes):
        self.store.update(ids, changes)

    def do_avatar(self, id, data):
        try:
            raw = None if data is None else base64.b64decode(data, validate=True)
        except (binascii.Error, ValueError, TypeError):
            raise AppError(tr("Not a valid image.")) from None
        self.store.set_avatar(id, raw)

    def do_open(self, id):
        with self.store.lock:
            profile = self.store.get(id)
            plan = self.performance.plan
            process = self.brave.open(profile, self.store.browser_dir(id),
                                      self.extensions.dirs(profile["ext_off"]), plan.flags, plan.sleep)
            self.crashed.discard(id)
            self.store.touch(id)
        if process:
            threading.Thread(target=self._watch, args=(id, process), daemon=True).start()

    def _watch(self, id, process):
        """A crash right after opening is usually caused by the graphics card."""
        try:
            code = process.wait(START_SECONDS)
        except subprocess.TimeoutExpired:
            return
        with self.store.lock:
            if code and id in self.store.profiles and not browser.find_pid(self.store.browser_dir(id)):
                self.crashed.add(id)

    def do_dismiss(self):
        self.crashed.clear()

    def do_performance(self, changes):
        with self.store.lock:
            self.performance.save(changes)

    def do_memory(self, count):
        free = free_ram_gb()
        return {"free_gb": round(free, 1), "low": low_memory(count, free)}

    def do_close(self, id):
        browser.close(self.store.browser_dir(id))

    def do_tile(self):
        return browser.tile([self.store.browser_dir(p) for p in self.running()])

    def do_duplicate(self, id):
        return self.store.duplicate(id)

    def do_trash(self, id):
        with self.store.lock:
            self._stopped(id)
            self.store.trash(id)

    def do_restore(self, id):
        self.store.restore(id)

    def do_purge(self, id):
        self.store.purge(id)

    def do_ext_add(self, link):
        with self.store.lock:
            return self.extensions.add_from_store(link, self.brave.version, not self.running())

    def do_ext_remove(self, id):
        with self.store.lock:
            if self.running():
                raise AppError(tr("Close all profiles before removing an extension."))
            self.extensions.remove(id)

    def upload_extension(self, data):
        with self.store.lock:
            return self.extensions.add(data, not self.running())


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def reply(self, status, body=b"", mime="application/json", cache="no-store"):
        self.send_response(status)
        self.send_header("Content-Type", mime + ("; charset=utf-8" if "image" not in mime else ""))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; img-src 'self' blob: data:; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def json(self, status, value):
        self.reply(status, json.dumps(value, ensure_ascii=False).encode("utf-8"))

    def allowed(self, token):
        # Check Host, so a website cannot use a domain that points to 127.0.0.1.
        return (self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"
                and hmac.compare_digest(token.encode(), self.server.token.encode()))

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path in UI_FILES:
            name, mime = UI_FILES[url.path]
            with open(os.path.join(UI_DIR, name), "rb") as f:
                return self.reply(200, f.read(), mime)
        token = self.headers.get("X-Token") or parse_qs(url.query).get("k", [""])[0]
        if not self.allowed(token):
            return self.json(403, {"error": tr("This session has ended. Open the app again.")})
        api, parts = self.server.api, url.path.strip("/").split("/")
        try:
            if url.path == "/api/state":
                return self.json(200, api.state())
            if len(parts) == 2 and parts[0] in ("avatar", "exticon"):
                path = (api.store.path(parts[1], "avatar") if parts[0] == "avatar"
                        else api.extensions.icon(parts[1]))
                if path and os.path.isfile(path):
                    with open(path, "rb") as f:
                        data = f.read()
                    if image_type(data):
                        return self.reply(200, data, image_type(data), "private, max-age=86400")
        except AppError as e:
            return self.json(400, {"error": str(e)})
        self.json(404, {"error": tr("Not found.")})

    def do_POST(self):
        size = self.headers.get("Content-Length", "")
        upload = self.path == "/api/ext_upload"
        # Only accept the secret as a header: other websites cannot send this header.
        if not self.allowed(self.headers.get("X-Token", "")):
            self.close_connection = True
            return self.json(403, {"error": tr("This session has ended. Open the app again.")})
        if not size.isdigit() or int(size) > (MAX_PACKAGE if upload else MAX_JSON):
            self.close_connection = True
            return self.json(413, {"error": tr("The upload is too large.")})
        body, api = self.rfile.read(int(size)), self.server.api
        try:
            if upload:
                return self.json(200, {"result": api.upload_extension(body)})
            action = getattr(api, "do_" + self.path.removeprefix("/api/"), None)
            if not action:
                return self.json(404, {"error": tr("Not found.")})
            self.json(200, {"result": action(**json.loads(body or b"{}"))})
        except AppError as e:
            self.json(400, {"error": str(e)})
        except (TypeError, ValueError) as e:
            self.json(400, {"error": tr("Not a valid request: {error}", error=e)})
        except OSError as e:
            self.json(500, {"error": tr("System error: {error}", error=e)})


def make_server(api, port=0):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    server.api, server.token = api, secrets.token_urlsafe(32)
    return server
