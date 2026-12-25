"""Start, detect and control Brave windows (Windows only)."""
import ctypes
import glob
import json
import math
import os
import re
import struct
import subprocess
from ctypes import wintypes

from .i18n import tr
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
IDC_EXIT = 34031  # the "Exit" command in Brave's menu (chrome_command_ids.h in Chromium)
OPENED_URLS = "brave_multi_urls"
RESTORE_TABS = 1  # "Continue where you left off", Brave's default


def find_pid(user_data_dir):
    """Every running Brave has a hidden window named after its data folder."""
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
    """Skip dialogs. Always-on-top windows such as picture-in-picture ignore Brave's commands, so they go last."""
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
    """Exit like "Exit" in Brave's menu, so Brave saves cookies and every window.

    Closing windows one by one makes Brave remember only the last. Sent to one window only, so no question shows twice.
    """
    pid = find_pid(user_data_dir)
    for hwnd in main_windows(pid)[:1] if pid else []:
        user32.PostMessageW(hwnd, WM_COMMAND, IDC_EXIT, 0)


def _session_tabs(data):
    """Addresses of the tabs still open in a Chromium session file (SNSS)."""
    if data[:4] != b"SNSS" or struct.unpack_from("<i", data, 4)[0] not in (1, 3):
        raise ValueError("unknown format")
    urls, window_of, pos = {}, {}, 8
    while pos + 3 <= len(data):
        size, command = struct.unpack_from("<HB", data, pos)
        body = data[pos + 3:pos + 2 + size]
        pos += 2 + size
        if size == 0 or pos > len(data):
            break  # Brave exited while writing
        if command == 0:  # which window a tab belongs to
            window, tab = struct.unpack_from("<ii", body)
            window_of[tab] = window
        elif command == 6:  # a tab goes to an address
            tab, _, length = struct.unpack_from("<iii", body, 4)
            urls.setdefault(tab, []).append(body[16:16 + length].decode("utf-8", "replace"))
        elif command == 16:  # tab closed
            urls.pop(struct.unpack_from("<i", body)[0], None)
        elif command == 17:  # window closed
            closed = struct.unpack_from("<i", body)[0]
            urls = {t: u for t, u in urls.items() if window_of.get(t) != closed}
    return list(urls.values())


def has_tabs_to_restore(user_data_dir):
    """Whether Brave has old tabs to restore next time, including its Restore button after a crash."""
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
        return True  # if unreadable, assume it has, so nothing opens twice
    return any(not re.match(r"(chrome|brave)://(newtab|new-tab-page)\b", url) for urls in tabs for url in urls)


def start_pages(profile, user_data_dir):
    """Pages to open this time. When Brave restores old tabs, only pages newly added to the profile."""
    if not has_tabs_to_restore(user_data_dir):
        return profile["urls"]
    prefs_path = os.path.join(user_data_dir, "Default", "Preferences")
    prefs = read_json(prefs_path) if os.path.exists(prefs_path) else {}
    opened = prefs.get(OPENED_URLS, profile["urls"])
    return [url for url in profile["urls"] if url not in opened]


def tile(user_data_dirs):
    """Arrange the profile windows in a grid on the main screen."""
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
    """Put unused tabs to sleep (1: medium, 2: maximum). None: give back the earlier setting."""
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
        """For example 150.1.92.134: Chromium 150, Brave 1.92.134."""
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
            # Keep WebRTC from bypassing the proxy and revealing the real network address.
            args += [f"--proxy-server={profile['proxy']}",
                     "--webrtc-ip-handling-policy=disable_non_proxied_udp"]
        if extension_dirs:
            if any("," in d for d in extension_dirs):
                raise AppError(tr("The app's folder path contains a comma, so Brave cannot load extensions. "
                                  "Move the app to another folder."))
            args.append("--load-extension=" + ",".join(extension_dirs))
        return args + start_pages(profile, user_data_dir)

    def open(self, profile, user_data_dir, extension_dirs=(), flags=(), sleep=None):
        """Returns the new process, or None if the profile was already open."""
        if not self.installed:
            raise AppError(tr("Brave is not installed. Run start.cmd to download it."))
        if find_pid(user_data_dir):
            focus(user_data_dir)
            return None
        command = self.command(profile, user_data_dir, extension_dirs, flags)
        self._personalize(profile, user_data_dir, sleep)
        try:
            return subprocess.Popen(command, cwd=self.app_dir)
        except OSError as e:
            raise AppError(tr("Could not open Brave: {error}", error=e)) from e

    @staticmethod
    def _personalize(profile, user_data_dir, sleep=None):
        """Put the name, color and tab sleep mode into Brave. Only call while its Brave is closed."""
        prefs_path = os.path.join(user_data_dir, "Default", "Preferences")
        os.makedirs(os.path.dirname(prefs_path), exist_ok=True)
        new = not os.path.exists(prefs_path)
        prefs = {} if new else read_json(prefs_path)
        before = json.dumps(prefs)
        prefs.setdefault("profile", {})["name"] = profile["name"]
        prefs[OPENED_URLS] = profile.get("urls", [])
        # Only recolor the window when the profile color changes, to keep a theme chosen in Brave.
        if prefs.get("brave_multi_color") != profile["color"]:
            prefs["brave_multi_color"] = profile["color"]
            argb = 0xFF000000 | int(profile["color"][1:], 16)
            theme = prefs.setdefault("browser", {}).setdefault("theme", {})
            theme.update(user_color2=argb - (1 << 32), color_variant2=1)
        if new:
            # The "close multiple tabs" question would block the manager's Close button. Can be turned
            # back on in Brave.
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
