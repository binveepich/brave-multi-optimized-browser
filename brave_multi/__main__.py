"""Khởi động: mở máy chủ nội bộ rồi hiện giao diện trong một cửa sổ Brave riêng."""
import ctypes
import os
import subprocess
import sys
import threading
import time

from . import browser
from .browser import Brave
from .extensions import Extensions
from .performance import COMPAT_FLAGS
from .server import START_SECONDS, Api, make_server
from .store import AppError, Store, write_json

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def prepare_window(user_data_dir):
    """Cửa sổ quản lý không cần dịch trang hay gửi số liệu. Không áp dụng cho các profile."""
    prefs = os.path.join(user_data_dir, "Default", "Preferences")
    if not os.path.exists(prefs):
        os.makedirs(os.path.dirname(prefs), exist_ok=True)
        write_json(prefs, {"translate": {"enabled": False}})
        write_json(os.path.join(user_data_dir, "Local State"),
                   {"brave": {"p3a": {"enabled": False, "notice_acknowledged": True}}})


def show_window(brave, ui_data, url, flags):
    """Hiện cửa sổ quản lý và chờ nó đóng. Trả về False nếu Brave tự tắt vì lỗi ngay khi mở."""
    started = time.monotonic()
    # Cửa sổ quản lý dùng thư mục dữ liệu riêng, tách khỏi mọi profile.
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
            raise AppError("Hãy đóng cửa sổ Brave Multi đang mở rồi thử lại.")
        time.sleep(.1)


def main(compat=False):
    ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
    root = os.path.join(BASE, "workspace")
    ui_data = os.path.join(root, "ui")
    if compat:
        close_window(ui_data)
    elif browser.focus(ui_data):
        return
    brave = Brave(os.path.join(BASE, "app"))
    if not brave.installed:
        raise AppError("Chưa có Brave. Hãy chạy start.cmd để tải.")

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
            raise AppError("Brave tự tắt ngay khi mở, dù đã bật chế độ tương thích. "
                           "Hãy chạy update.cmd để cập nhật Brave.")
        if ctypes.windll.user32.MessageBoxW(
                None, "Brave tự tắt ngay khi mở. Lỗi này thường do card đồ họa.\n\n"
                "Bật chế độ tương thích rồi mở lại?", "Brave Multi", 0x34) != 6:
            return
        api.do_performance({"compat": True})


if __name__ == "__main__":
    try:
        main("--compat" in sys.argv[1:])
    except (AppError, OSError) as e:
        ctypes.windll.user32.MessageBoxW(None, str(e), "Brave Multi", 0x10)
        sys.exit(1)
