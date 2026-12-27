"""Start of the packaged BmoB.exe, which has no console and no .cmd steps before it.

BmoB.exe            get Brave if it is missing, then open the manager
BmoB.exe --compat   the same, in compatibility mode
BmoB.exe --update   update Brave
"""
import ctypes
import os
import sys
import zipfile
from contextlib import contextmanager, redirect_stdout

from . import BASE, __main__ as manager, fetch
from .browser import Brave
from .i18n import tr
from .performance import Performance
from .store import AppError

TITLE = "Brave Multi-Optimized Browser"


def message(text, flags):
    ctypes.windll.user32.MessageBoxW(None, text, TITLE, flags)


@contextmanager
def console():
    """A window that shows the download progress. Only needed when there is no console yet."""
    if sys.stdout is not None:
        yield
        return
    ctypes.windll.kernel32.AllocConsole()
    ctypes.windll.kernel32.SetConsoleTitleW(TITLE)
    try:
        with open("CONOUT$", "w", encoding="utf-8") as out, redirect_stdout(out):
            yield
    finally:
        ctypes.windll.kernel32.FreeConsole()


def run(args):
    update = "--update" in args
    Performance(os.path.join(BASE, "workspace"))  # loads the language for the messages
    if update or not Brave(os.path.join(BASE, "app")).installed:
        with console():
            fetch.main(update)
    if update:
        message(tr("Brave is up to date."), 0x40)
    else:
        manager.main("--compat" in args)


def main(args):
    try:
        run(args)
    except (AppError, OSError, RuntimeError, KeyError, ValueError, zipfile.BadZipFile) as e:
        message(str(e), 0x10)
        sys.exit(1)
