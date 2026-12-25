"""Download the latest stable Brave from Brave's official releases.

python -m brave_multi.fetch            first installation
python -m brave_multi.fetch --update   replace the installed version with the latest one
"""
import hashlib
import json
import os
import re
import shutil
import sys
import urllib.request
import zipfile

LATEST = "https://api.github.com/repos/brave/brave-browser/releases/latest"
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def latest():
    with urllib.request.urlopen(LATEST, timeout=30) as r:
        release = json.load(r)
    name = f"brave-{release['tag_name']}-win32-x64.zip"
    asset = next((a for a in release["assets"] if a["name"] == name), None)
    digest = re.fullmatch(r"sha256:([0-9a-f]{64})", (asset or {}).get("digest") or "")
    if not digest:
        raise RuntimeError(f"Release {release['tag_name']} has no {name} with a SHA-256 checksum.")
    return release["tag_name"].lstrip("v"), asset["browser_download_url"], digest[1]


def download(url, path, expected):
    digest, done, shown = hashlib.sha256(), 0, -1
    with urllib.request.urlopen(url, timeout=60) as r, open(path, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        while chunk := r.read(1 << 20):
            f.write(chunk)
            digest.update(chunk)
            done += len(chunk)
            percent = done * 100 // total if total else 0
            if percent != shown:
                shown = percent
                print(f"\rDownloading Brave: {percent}%", end="", flush=True)
    print()
    if digest.hexdigest() != expected:
        raise RuntimeError("The downloaded file does not match its SHA-256 checksum. Stopped.")


def install(base, url, expected):
    app, work = os.path.join(base, "app"), os.path.join(base, ".brave-download")
    new, old = os.path.join(work, "app"), os.path.join(work, "old")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    try:
        archive = os.path.join(work, "brave.zip")
        download(url, archive, expected)
        print("Unpacking...")
        with zipfile.ZipFile(archive) as z:
            z.extractall(new)
        if not os.path.isfile(os.path.join(new, "brave.exe")):
            raise RuntimeError("The downloaded package has no brave.exe.")
        if os.path.exists(app):
            try:
                os.rename(app, old)
            except OSError:
                raise RuntimeError("Brave is running. Close all its windows and try again.") from None
        try:
            os.rename(new, app)
        except OSError:
            if os.path.exists(old):
                os.rename(old, app)
            raise
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main(update):
    from .browser import Brave
    brave = Brave(os.path.join(BASE, "app"))
    if brave.installed and not update:
        print("Brave is already installed. Add --update to update it.")
        return
    version, url, digest = latest()
    if brave.installed and brave.version.endswith("." + version):
        print(f"Brave {version} is already the latest version.")
        return
    print(f"Brave {version}")
    install(BASE, url, digest)
    print("Done.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        main("--update" in sys.argv[1:])
    except (OSError, RuntimeError, KeyError, ValueError, zipfile.BadZipFile) as e:
        sys.exit(f"Error: {e}")
