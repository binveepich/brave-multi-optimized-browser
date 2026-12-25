"""Chạy, nhận biết và điều khiển các cửa sổ Brave (Windows)."""
import ctypes
import glob
import json
import math
import os
import re
import struct
import subprocess
from ctypes import wintypes

from .store import AppError, read_json, write_json

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowExW.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.SwitchToThisWindow.argtypes = [wintypes.HWND, wintypes.BOOL]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.IsWindowVisible.argtypes = user32.IsIconic.argtypes = [wintypes.HWND]
user32.GetWindow.argtypes, user32.GetWindow.restype = [wintypes.HWND, wintypes.UINT], wintypes.HWND
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]
ENUM_PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = [ENUM_PROC, wintypes.LPARAM]
SLEEP_BEFORE = "brave_multi_sleep_before"
HWND_MESSAGE, WM_COMMAND, SW_RESTORE, SPI_GETWORKAREA = -3, 0x0111, 9, 0x0030
GW_OWNER, GWL_EXSTYLE, WS_EX_TOPMOST = 4, -20, 0x0008
IDC_EXIT = 34031  # lệnh "Thoát" trong menu của Brave (chrome_command_ids.h của Chromium)
OPENED_URLS = "brave_multi_urls"
RESTORE_TABS = 1  # "Tiếp tục từ nơi bạn đã dừng lại", mặc định của Brave


def find_pid(user_data_dir):
    """Mỗi Brave đang chạy có một cửa sổ ẩn mang tên thư mục dữ liệu của nó."""
    hwnd = user32.FindWindowExW(HWND_MESSAGE, None, "Chrome_MessageWindow", user_data_dir)
    if not hwnd:
        return None
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value or None


def windows_of(pid):
    found = []

    def visit(hwnd, _):
        owner, name = wintypes.DWORD(), ctypes.create_unicode_buffer(64)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            user32.GetClassNameW(hwnd, name, 64)
            if name.value.startswith("Chrome_WidgetWin"):
                found.append(hwnd)
        return True

    user32.EnumWindows(ENUM_PROC(visit), 0)
    return found


def main_windows(pid):
    """Bỏ hộp thoại. Cửa sổ luôn nổi như video thu nhỏ không nhận lệnh của Brave nên xếp cuối."""
    return sorted((w for w in windows_of(pid) if not user32.GetWindow(w, GW_OWNER)),
                  key=lambda w: user32.GetWindowLongW(w, GWL_EXSTYLE) & WS_EX_TOPMOST)


def focus(user_data_dir):
    pid = find_pid(user_data_dir)
    windows = windows_of(pid) if pid else []
    if windows:
        if user32.IsIconic(windows[0]):
            user32.ShowWindow(windows[0], SW_RESTORE)
        user32.SwitchToThisWindow(windows[0], True)
    return bool(windows)


def close(user_data_dir):
    """Thoát như menu "Thoát" của Brave, để Brave lưu cookie và mọi cửa sổ.

    Đóng từng cửa sổ thì Brave chỉ nhớ cửa sổ cuối. Chỉ gửi tới một cửa sổ để không hiện trùng hộp hỏi.
    """
    pid = find_pid(user_data_dir)
    for hwnd in main_windows(pid)[:1] if pid else []:
        user32.PostMessageW(hwnd, WM_COMMAND, IDC_EXIT, 0)


def _session_tabs(data):
    """Địa chỉ của các tab còn mở trong một file phiên của Chromium (SNSS)."""
    if data[:4] != b"SNSS" or struct.unpack_from("<i", data, 4)[0] not in (1, 3):
        raise ValueError("định dạng lạ")
    urls, window_of, pos = {}, {}, 8
    while pos + 3 <= len(data):
        size, command = struct.unpack_from("<HB", data, pos)
        body = data[pos + 3:pos + 2 + size]
        pos += 2 + size
        if size == 0 or pos > len(data):
            break  # Brave tắt giữa lúc ghi
        if command == 0:  # tab thuộc cửa sổ nào
            window, tab = struct.unpack_from("<ii", body)
            window_of[tab] = window
        elif command == 6:  # tab đi tới một địa chỉ
            tab, _, length = struct.unpack_from("<iii", body, 4)
            urls.setdefault(tab, []).append(body[16:16 + length].decode("utf-8", "replace"))
        elif command == 16:  # đóng tab
            urls.pop(struct.unpack_from("<i", body)[0], None)
        elif command == 17:  # đóng cửa sổ
            closed = struct.unpack_from("<i", body)[0]
            urls = {t: u for t, u in urls.items() if window_of.get(t) != closed}
    return list(urls.values())


def has_tabs_to_restore(user_data_dir):
    """Lần mở tới Brave có tab cũ để khôi phục không, kể cả qua nút Khôi phục sau khi tắt đột ngột."""
    profile_dir = os.path.join(user_data_dir, "Default")
    secure = os.path.join(profile_dir, "Secure Preferences")
    files = glob.glob(os.path.join(glob.escape(profile_dir), "Sessions", "Session_*"))
    if not files:
        return False
    try:
        session = read_json(secure).get("session", {}) if os.path.exists(secure) else {}
        if session.get("restore_on_startup", RESTORE_TABS) != RESTORE_TABS:
            return False
        with open(max(files), "rb") as f:
            tabs = _session_tabs(f.read())
    except (AppError, OSError, ValueError, struct.error):
        return True  # không đọc được thì coi như có, để không mở trùng
    return any(not re.match(r"(chrome|brave)://(newtab|new-tab-page)\b", url) for urls in tabs for url in urls)


def start_pages(profile, user_data_dir):
    """Trang cần mở lần này. Brave tự khôi phục tab cũ, nên khi đó chỉ mở trang mới thêm vào profile."""
    if not has_tabs_to_restore(user_data_dir):
        return profile["urls"]
    prefs_path = os.path.join(user_data_dir, "Default", "Preferences")
    prefs = read_json(prefs_path) if os.path.exists(prefs_path) else {}
    opened = prefs.get(OPENED_URLS, profile["urls"])
    return [url for url in profile["urls"] if url not in opened]


def tile(user_data_dirs):
    """Xếp cửa sổ của các profile thành lưới trên màn hình chính."""
    windows = [w[0] for w in (windows_of(p) for p in map(find_pid, user_data_dirs) if p) if w]
    if not windows:
        return 0
    area = wintypes.RECT()
    user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(area), 0)
    cols = math.ceil(math.sqrt(len(windows)))
    rows = math.ceil(len(windows) / cols)
    w, h = (area.right - area.left) // cols, (area.bottom - area.top) // rows
    for i, hwnd in enumerate(windows):
        user32.ShowWindow(hwnd, SW_RESTORE)
        user32.SetWindowPos(hwnd, 0, area.left + i % cols * w, area.top + i // cols * h, w, h, 0x0040)
    return len(windows)


def _set_tab_sleep(state, level):
    """Cho tab lâu không dùng ngủ (1: vừa, 2: tối đa). None: trả lại cài đặt có trước đó."""
    if level is None and SLEEP_BEFORE not in state:
        return
    saver = state.setdefault("performance_tuning", {}).setdefault("high_efficiency_mode", {})
    own = {k: saver.pop(k) for k in ("state", "aggressiveness") if k in saver}
    if level is None:
        saver.update(state.pop(SLEEP_BEFORE))
    else:
        state.setdefault(SLEEP_BEFORE, own)
        saver.update(state=2, aggressiveness=level)


class Brave:
    def __init__(self, app_dir):
        self.exe = os.path.join(app_dir, "brave.exe")
        self.app_dir = app_dir

    @property
    def installed(self):
        return os.path.isfile(self.exe)

    @property
    def version(self):
        """Ví dụ 150.1.92.134: Chromium 150, Brave 1.92.134."""
        for pattern in ("*.manifest", os.path.join("*", "*.manifest")):
            for path in glob.glob(os.path.join(glob.escape(self.app_dir), pattern)):
                m = re.fullmatch(r"(\d+(?:\.\d+){3})\.manifest", os.path.basename(path))
                if m:
                    return m[1]
        return ""

    def command(self, profile, user_data_dir, extension_dirs=(), flags=()):
        args = [
            self.exe,
            f"--user-data-dir={user_data_dir}",
            "--no-first-run",
            "--no-default-browser-check",
            *flags,
        ]
        if profile["lang"]:
            args.append(f"--lang={profile['lang']}")
        if profile["proxy"]:
            # Chặn WebRTC đi vòng qua proxy và để lộ địa chỉ mạng thật.
            args += [f"--proxy-server={profile['proxy']}",
                     "--webrtc-ip-handling-policy=disable_non_proxied_udp"]
        if extension_dirs:
            if any("," in d for d in extension_dirs):
                raise AppError("Đường dẫn cài đặt có dấu phẩy nên Brave không nạp được extension. "
                               "Hãy chuyển phần mềm sang thư mục khác.")
            args.append("--load-extension=" + ",".join(extension_dirs))
        return args + start_pages(profile, user_data_dir)

    def open(self, profile, user_data_dir, extension_dirs=(), flags=(), sleep=None):
        """Trả về tiến trình vừa chạy, hoặc None nếu profile đã mở sẵn."""
        if not self.installed:
            raise AppError("Chưa có Brave. Hãy chạy start.cmd để tải.")
        if find_pid(user_data_dir):
            focus(user_data_dir)
            return None
        command = self.command(profile, user_data_dir, extension_dirs, flags)
        self._personalize(profile, user_data_dir, sleep)
        try:
            return subprocess.Popen(command, cwd=self.app_dir)
        except OSError as e:
            raise AppError(f"Không mở được Brave: {e}") from e

    @staticmethod
    def _personalize(profile, user_data_dir, sleep=None):
        """Đưa tên, màu và chế độ tab ngủ vào Brave. Chỉ gọi khi Brave của profile đang tắt."""
        prefs_path = os.path.join(user_data_dir, "Default", "Preferences")
        os.makedirs(os.path.dirname(prefs_path), exist_ok=True)
        new = not os.path.exists(prefs_path)
        prefs = {} if new else read_json(prefs_path)
        before = json.dumps(prefs)
        prefs.setdefault("profile", {})["name"] = profile["name"]
        prefs[OPENED_URLS] = profile.get("urls", [])
        # Chỉ đổi màu cửa sổ khi màu profile đổi, để giữ giao diện người dùng tự chọn trong Brave.
        if prefs.get("brave_multi_color") != profile["color"]:
            prefs["brave_multi_color"] = profile["color"]
            argb = 0xFF000000 | int(profile["color"][1:], 16)
            theme = prefs.setdefault("browser", {}).setdefault("theme", {})
            theme.update(user_color2=argb - (1 << 32), color_variant2=1)
        if new:
            # Hộp hỏi "đóng nhiều tab" sẽ chặn nút Đóng của trình quản lý. Bật lại được trong Brave.
            prefs["brave"] = {"enable_window_closing_confirm": False}
        if json.dumps(prefs) != before:
            write_json(prefs_path, prefs)

        state_path = os.path.join(user_data_dir, "Local State")
        state = read_json(state_path) if os.path.exists(state_path) else {}
        before = json.dumps(state)
        _set_tab_sleep(state, sleep)
        info = state.setdefault("profile", {}).setdefault("info_cache", {}).setdefault("Default", {})
        if info.get("name") != profile["name"]:
            info.update(name=profile["name"], is_using_default_name=False)
        if json.dumps(state) != before:
            write_json(state_path, state)
