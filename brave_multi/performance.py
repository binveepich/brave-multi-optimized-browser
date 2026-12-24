"""Chọn mức tối ưu theo cấu hình máy.

Để "auto" thì mức được tính lại mỗi lần chạy, nên chép thư mục sang máy khác vẫn hợp với máy đó.
"""
import ctypes
import os
from ctypes import wintypes
from dataclasses import asdict, dataclass

from .store import AppError, read_json, write_json

DEFAULTS = {"mode": "auto", "animation": "auto", "sleep": "auto", "compat": False}
CHOICES = {
    "mode": ("auto", "light", "balanced", "full"),
    "animation": ("auto", "full", "reduced", "off"),
    "sleep": ("auto", "on", "brave"),
}
ANIMATION_FLAGS = {
    "full": (),
    "reduced": ("--animation-duration-scale=0.5",),
    # Cờ cuối báo cho trang web biết để trang cũng bớt hiệu ứng.
    "off": ("--animation-duration-scale=0", "--wm-window-animations-disabled",
            "--disable-smooth-scrolling", "--force-prefers-reduced-motion"),
}
COMPAT_FLAGS = ("--disable-gpu",)
GB_PER_PROFILE = 0.3  # đo với một trang trống; trang thật tốn hơn
GB_RESERVE = 1.0  # chừa lại cho Windows


@dataclass
class Machine:
    ram_gb: float
    threads: int
    hdd: bool = False  # dữ liệu nằm trên ổ cơ


@dataclass
class Plan:
    mode: str
    animation: str
    flags: tuple
    sleep: int | None  # None: không động vào cài đặt của Brave; 1: vừa; 2: tối đa
    gap_ms: int  # nghỉ giữa hai lần mở khi mở nhiều profile; 0: mở ngay
    confirm_at: int  # hỏi lại khi mở từ chừng này profile một lúc


class _Memory(ctypes.Structure):
    _fields_ = [("length", wintypes.DWORD), ("load", wintypes.DWORD),
                *((n, ctypes.c_ulonglong) for n in ("total", "free", "page_total", "page_free",
                                                    "virtual_total", "virtual_free", "extended"))]


def _memory():
    m = _Memory(length=ctypes.sizeof(_Memory))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m


def free_ram_gb():
    return _memory().free / 2**30


def is_hdd(drive):
    """True nếu là ổ cơ; False nếu là SSD hoặc không hỏi được. `drive` có dạng "D:"."""
    k = ctypes.WinDLL("kernel32")
    k.CreateFileW.restype = wintypes.HANDLE
    k.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                              wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    k.DeviceIoControl.argtypes = (wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                  ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p)
    k.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = k.CreateFileW(rf"\\.\{drive}", 0, 3, None, 3, 0, None)
    if handle == wintypes.HANDLE(-1).value:
        return False
    try:
        query = (wintypes.DWORD * 3)(7, 0, 0)  # StorageDeviceSeekPenaltyProperty
        answer, size = (wintypes.DWORD * 3)(), wintypes.DWORD()
        ok = k.DeviceIoControl(handle, 0x2D1400, query, 12, answer, 12, ctypes.byref(size), None)
        return bool(ok and answer[2] & 0xFF)
    finally:
        k.CloseHandle(handle)


def this_machine(folder):
    drive = os.path.splitdrive(os.path.abspath(folder))[0]
    return Machine(_memory().total / 2**30, os.cpu_count() or 1, len(drive) == 2 and is_hdd(drive))


def clean(settings):
    """Bỏ giá trị lạ, ví dụ khi file cài đặt bị sửa tay."""
    result = {k: settings.get(k) if settings.get(k) in names else DEFAULTS[k]
              for k, names in CHOICES.items()}
    result["compat"] = settings.get("compat") is True
    return result


def suggested_mode(m):
    # Máy 8 GB hay 16 GB thường chỉ báo 7,x và 15,x vì phần cứng giữ lại một ít.
    if m.ram_gb < 8.5 or m.threads <= 4:
        return "light"
    if m.ram_gb < 16.5 or m.threads <= 8:
        return "balanced"
    return "full"


def make_plan(settings, m):
    mode = settings["mode"] if settings["mode"] != "auto" else suggested_mode(m)
    animation, sleep, gap, confirm_at, flags = {
        "light": ("off", 2, 2500, 3, ("--renderer-process-limit=3",)),
        "balanced": ("reduced", 1, 1000, 6, ()),
        "full": ("full", None, 0, 6, ()),
    }[mode]
    if settings["animation"] != "auto":
        animation = settings["animation"]
    if settings["sleep"] != "auto":
        sleep = (sleep or 1) if settings["sleep"] == "on" else None
    if m.hdd:
        gap = max(gap, 1500)  # ổ cơ rất chậm khi nhiều Brave cùng đọc
    flags += ANIMATION_FLAGS[animation]
    if settings["compat"]:
        flags += COMPAT_FLAGS
    return Plan(mode, animation, flags, sleep, gap, confirm_at)


def low_memory(count, free_gb):
    return count * GB_PER_PROFILE > free_gb - GB_RESERVE


class Performance:
    """Cài đặt trong workspace/settings.json và kế hoạch suy ra từ đó."""

    def __init__(self, root):
        self.path = os.path.join(root, "settings.json")
        self.machine = this_machine(root)
        try:
            saved = read_json(self.path)
        except AppError:
            saved = {}  # chưa có hoặc hỏng: dùng mặc định
        self._use(clean(saved))

    def _use(self, settings):
        self.settings, self.plan = settings, make_plan(settings, self.machine)

    def save(self, changes):
        settings = {**self.settings, **changes}
        if settings != clean(settings):
            raise AppError("Cài đặt hiệu năng không hợp lệ.")
        write_json(self.path, settings)
        self._use(settings)

    def info(self):
        return {"settings": self.settings, "plan": asdict(self.plan),
                "machine": {**asdict(self.machine), "ram_gb": round(self.machine.ram_gb)}}
