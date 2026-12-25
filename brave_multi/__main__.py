"""Startup: run the local server, then show the interface in its own Brave window."""
import ctypes
import os
import subprocess
import sys
import threading
import time

from . import browser
from .browser import Brave
from .extensions import Extensions
from .i18n import tr
from .performance import COMPAT_FLAGS, Performance
from .server import START_SECONDS, Api, make_server
from .store import AppError, Store, write_json

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def prepare_window(user_data_dir):
    """The manager window needs no page translation or metrics. Profiles are not affected."""
    prefs = os.path.join(user_data_dir, "Default", "Preferences")
    if not os.path.exists(prefs):
        os.makedirs(os.path.dirname(prefs), exist_ok=True)
        write_json(prefs, {"translate": {"enabled": False}})
        write_json(os.path.join(user_data_dir, "Local State"),
                   {"brave": {"p3a": {"enabled": False, "notice_acknowledged": True}}})


def show_window(brave, ui_data, url, flags):
    """Show the manager window and wait for it to close. False if Brave crashed right away."""
    started = time.monotonic()
    # The manager window has its own data folder, separate from every profile.
    code = subprocess.Popen([
        brave.exe, f"--user-data-dir={ui_data}", "--no-first-run", "--no-default-browser-check",
        "--disable-background-mode", "--disable-extensions",
        "--disable-features=MediaRouter", *flags,
        "--window-size=1240,820", f"--app={url}",
    ], cwd=brave.app_dir).wait()
    return not code or time.monotonic() - started > START_SECONDS


def close_window(ui_data):
    browser.close(ui_data)
    end = time.monotonic() + 10
    while browser.find_pid(ui_data):
        if time.monotonic() > end:
            raise AppError(tr("Close the open BMOB window and try again."))
        time.sleep(.1)


def main(compat=False):
    ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
    root = os.path.join(BASE, "workspace")
    ui_data = os.path.join(root, "ui")
    Performance(root)  # loads the language for the messages below
    if compat:
        close_window(ui_data)
    elif browser.focus(ui_data):
        return
    brave = Brave(os.path.join(BASE, "app"))
    if not brave.installed:
        raise AppError(tr("Brave is not installed. Run start.cmd to download it."))

    api = Api(Store(root), brave, Extensions(root))
    if compat:
        api.do_performance({"compat": True})
    server = make_server(api)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    prepare_window(ui_data)
    url = f"http://127.0.0.1:{server.server_port}/?k={server.token}"
    while True:
        compat = api.performance.settings["compat"]
        if show_window(brave, ui_data, url, COMPAT_FLAGS if compat else ()):
            return
        if compat:
            raise AppError(tr("Brave closed right after opening, even in compatibility mode. "
                              "Run update.cmd to update Brave."))
        if ctypes.windll.user32.MessageBoxW(
                None, tr("Brave closed right after opening. This is usually caused by the graphics "
                         "card.\n\nTurn on compatibility mode and open it again?"), "Brave Multi-Optimized Browser", 0x34) != 6:
            return
        api.do_performance({"compat": True})


if __name__ == "__main__":
    try:
        main("--compat" in sys.argv[1:])
    except (AppError, OSError) as e:
        ctypes.windll.user32.MessageBoxW(None, str(e), "Brave Multi-Optimized Browser", 0x10)
        sys.exit(1)
