"""Build dist/BmoB/ and dist/BmoB-win64.zip. Needs PyInstaller: pip install pyinstaller

app/ and workspace/ in dist/BmoB/ are kept and never go into the zip.

python exe/build.py
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)
DIST, WORK = os.path.join(BASE, "dist"), os.path.join(BASE, "build")
NEW, OUT = os.path.join(WORK, "out", "BmoB"), os.path.join(DIST, "BmoB")


def main():
    ui = os.path.join(BASE, "brave_multi", "ui")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--noconsole",
                    "--name", "BmoB", "--icon", os.path.join(HERE, "icon.ico"), "--paths", BASE, "--hidden-import", "brave_multi.__main__", "--add-data", f"{ui}{os.pathsep}brave_multi/ui",
                    "--distpath", os.path.dirname(NEW), "--workpath", WORK, "--specpath", WORK,
                    os.path.join(HERE, "bmob.py")], check=True, cwd=BASE)
    for name in ("safe-mode.cmd", "update.cmd", "README.txt"):
        shutil.copy(os.path.join(HERE, name), NEW)
    shutil.copy(os.path.join(BASE, "LICENSE"), NEW)
    shutil.copy(os.path.join(sys.base_prefix, "LICENSE.txt"), os.path.join(NEW, "PYTHON-LICENSE.txt"))
    archive = shutil.make_archive(os.path.join(DIST, "BmoB-win64"), "zip", os.path.dirname(NEW), "BmoB")
    os.makedirs(OUT, exist_ok=True)
    try:
        shutil.copy(os.path.join(NEW, "BmoB.exe"), OUT)  # first, as it fails while BmoB is running
    except PermissionError:
        sys.exit(f"Built {archive}, but dist/BmoB was not changed. Close BmoB and build again.")
    shutil.rmtree(os.path.join(OUT, "_internal"), ignore_errors=True)
    shutil.copytree(NEW, OUT, dirs_exist_ok=True)
    print(f"Built {OUT} and {archive}")


if __name__ == "__main__":
    main()
