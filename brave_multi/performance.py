"""App settings, and the performance mode that fits this PC.

"auto" is worked out again on every start, so a folder copied to another PC adapts to that PC.
"""
import ctypes
import os
import re
from ctypes import wintypes
from dataclasses import asdict, dataclass

from . import i18n
from .i18n import tr
from .store import AppError, read_json, write_json

DEFAULTS = {"mode": "auto", "animation": "auto", "sleep": "auto", "language": "en", "compat": False,
            "theme": "auto", "card": "medium", "details": True, "accent": "#ff5b2e"}
CHOICES = {
    "mode": ("auto", "light", "balanced", "full"),
    "animation": ("auto", "full", "reduced", "off"),
    "sleep": ("auto", "on", "brave"),
    "language": i18n.LANGUAGES,
    "theme": ("auto", "light", "dark"),
    "card": ("small", "medium", "large"),
}
ANIMATION_FLAGS = {
    "full": (),
    "reduced": ("--animation-duration-scale=0.5",),
    # The last flag tells websites, so that they reduce their animations too.
    "off": ("--animation-duration-scale=0", "--wm-window-animations-disabled",
            "--disable-smooth-scrolling", "--force-prefers-reduced-motion"),
}
COMPAT_FLAGS = ("--disable-gpu",)
GB_PER_PROFILE = 0.3  # measured with a blank page; real pages need more
GB_RESERVE = 1.0  # left for Windows


@dataclass
class Machine:
    ram_gb: float
    threads: int
    hdd: bool = False  # the data is on a hard disk


@dataclass
class Plan:
    mode: str
    animation: str
    flags: tuple
    sleep: int | None  # None: leave Brave's setting alone; 1: medium; 2: maximum
    gap_ms: int  # pause between two profiles when opening several; 0: none
    confirm_at: int  # ask first when opening this many profiles at once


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
    """True for a hard disk; False for an SSD or if unknown. `drive` looks like "D:"."""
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
    """Drop unknown values, for example after the settings file was edited by hand."""
    result = {k: settings.get(k) if settings.get(k) in names else DEFAULTS[k]
              for k, names in CHOICES.items()}
    for k in ("compat", "details"):
        result[k] = settings[k] if isinstance(settings.get(k), bool) else DEFAULTS[k]
    accent = settings.get("accent")
    valid = isinstance(accent, str) and re.fullmatch(r"#[0-9a-f]{6}", accent)
    result["accent"] = accent if valid else DEFAULTS["accent"]
    return result


def suggested_mode(m):
    # PCs with 8 or 16 GB usually report 7.x or 15.x, as the hardware reserves some.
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
        gap = max(gap, 1500)  # a hard disk is very slow when several Braves read at once
    flags += ANIMATION_FLAGS[animation]
    if settings["compat"]:
        flags += COMPAT_FLAGS
    return Plan(mode, animation, flags, sleep, gap, confirm_at)


def low_memory(count, free_gb):
    return count * GB_PER_PROFILE > free_gb - GB_RESERVE


class Performance:
    """The settings in workspace/settings.json and the plan that follows from them."""

    def __init__(self, root):
        self.path = os.path.join(root, "settings.json")
        self.machine = this_machine(root)
        try:
            saved = read_json(self.path)
        except AppError:
            saved = {}  # missing or broken: use the defaults
        self._use(clean(saved))

    def _use(self, settings):
        self.settings, self.plan = settings, make_plan(settings, self.machine)
        i18n.use(settings["language"])

    def save(self, changes):
        wanted = {**self.settings, **changes}
        settings = clean(wanted)
        if settings != wanted:
            raise AppError(tr("These settings are not valid."))
        write_json(self.path, settings)
        self._use(settings)

    def info(self):
        return {"settings": self.settings, "plan": asdict(self.plan),
                "machine": {**asdict(self.machine), "ram_gb": round(self.machine.ram_gb)}}
