"""Khởi động: mở máy chủ nội bộ rồi hiện giao diện trong một cửa sổ Brave riêng."""
import ctypes
import os
import subprocess
import sys
import threading

from . import browser
from .browser import Brave
from .extensions import Extensions
from .server import Api, make_server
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


def main():
    ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
    root = os.path.join(BASE, "workspace")
    ui_data = os.path.join(root, "ui")
    if browser.focus(ui_data):
        return
    brave = Brave(os.path.join(BASE, "app"))
    if not brave.installed:
        raise AppError("Chưa có Brave. Hãy chạy start.cmd để tải.")

    server = make_server(Api(Store(root), brave, Extensions(root)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    prepare_window(ui_data)
    # Cửa sổ quản lý dùng thư mục dữ liệu riêng, tách khỏi mọi profile.
    subprocess.Popen([
        brave.exe, f"--user-data-dir={ui_data}", "--no-first-run", "--no-default-browser-check",
        "--disable-background-mode", "--disable-extensions",
        "--disable-features=MediaRouter",
        "--window-size=1240,820", f"--app=http://127.0.0.1:{server.server_port}/?k={server.token}",
    ], cwd=brave.app_dir).wait()


if __name__ == "__main__":
    try:
        main()
    except (AppError, OSError) as e:
        ctypes.windll.user32.MessageBoxW(None, str(e), "Brave Multi", 0x10)
        sys.exit(1)
