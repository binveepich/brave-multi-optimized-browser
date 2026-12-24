"""Tải bản Brave ổn định mới nhất từ kho phát hành chính thức của Brave.

python -m brave_multi.fetch            cài lần đầu
python -m brave_multi.fetch --update   thay bản đang có bằng bản mới nhất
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
        raise RuntimeError(f"Bản phát hành {release['tag_name']} không có {name} kèm mã SHA-256.")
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
                print(f"\rĐang tải Brave: {percent}%", end="", flush=True)
    print()
    if digest.hexdigest() != expected:
        raise RuntimeError("File tải về không khớp SHA-256, đã dừng lại.")


def install(base, url, expected):
    app, work = os.path.join(base, "app"), os.path.join(base, ".brave-download")
    new, old = os.path.join(work, "app"), os.path.join(work, "old")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    try:
        archive = os.path.join(work, "brave.zip")
        download(url, archive, expected)
        print("Đang giải nén...")
        with zipfile.ZipFile(archive) as z:
            z.extractall(new)
        if not os.path.isfile(os.path.join(new, "brave.exe")):
            raise RuntimeError("Gói tải về không có brave.exe.")
        if os.path.exists(app):
            try:
                os.rename(app, old)
            except OSError:
                raise RuntimeError("Brave đang chạy. Hãy đóng mọi cửa sổ rồi thử lại.") from None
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
        print("Đã có Brave. Thêm --update để cập nhật.")
        return
    version, url, digest = latest()
    if brave.installed and brave.version.endswith("." + version):
        print(f"Brave {version} đã là bản mới nhất.")
        return
    print(f"Brave {version}")
    install(BASE, url, digest)
    print("Xong.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        main("--update" in sys.argv[1:])
    except (OSError, RuntimeError, KeyError, ValueError, zipfile.BadZipFile) as e:
        sys.exit(f"Lỗi: {e}")
