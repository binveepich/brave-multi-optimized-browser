"""Tải Brave Portable từ trang phát hành của Portapps, kiểm tra SHA-256 rồi giải nén.

Nâng cấp: đổi RELEASE và SHA256 theo https://github.com/portapps/brave-portable/releases
"""
import hashlib
import os
import shutil
import subprocess
import sys
import urllib.request

RELEASE = "1.92.134-100"
SHA256 = "1e39a5f42bd6a83d2776fa769ddbede2203e710d03f5113bc86b3af5ecde582b"
URL = ("https://github.com/portapps/brave-portable/releases/download/"
       f"{RELEASE}/brave-portable-win64-{RELEASE}.7z")
BASE = os.path.dirname(os.path.abspath(__file__))
PARTS = ("app", "brave-portable.exe")


def download(url, path, expected):
    digest, done = hashlib.sha256(), 0
    with urllib.request.urlopen(url, timeout=60) as r, open(path, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        while chunk := r.read(1 << 20):
            f.write(chunk)
            digest.update(chunk)
            done += len(chunk)
            if total:
                print(f"\rĐang tải: {done * 100 // total}%", end="", flush=True)
    print()
    if digest.hexdigest() != expected:
        raise RuntimeError("File tải về không khớp SHA-256, đã dừng lại.")


def install(base=BASE, url=URL, expected=SHA256):
    existing = [p for p in PARTS if os.path.exists(os.path.join(base, p))]
    if existing:
        # Không tự ghi đè bản đang dùng.
        raise RuntimeError(f"Đã có sẵn: {', '.join(existing)}. "
                           "Muốn cài lại thì đóng Brave, đổi tên hoặc chuyển chúng đi trước.")
    work = os.path.join(base, ".brave-download")
    shutil.rmtree(work, ignore_errors=True)
    out = os.path.join(work, "out")
    os.makedirs(out)
    try:
        archive = os.path.join(work, "brave.7z")
        download(url, archive, expected)
        print("Đang giải nén...")
        tar = os.path.join(os.environ["SystemRoot"], "System32", "tar.exe")
        subprocess.run([tar, "-xf", archive, "-C", out], check=True)
        if not all(os.path.exists(os.path.join(out, p)) for p in PARTS):
            raise RuntimeError("Gói tải về thiếu file cần thiết.")
        for p in PARTS:
            os.rename(os.path.join(out, p), os.path.join(base, p))
        info = os.path.join(out, "portapp.json")
        if os.path.exists(info):
            os.replace(info, os.path.join(base, "portapp.json"))
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        install()
    except (OSError, RuntimeError, subprocess.CalledProcessError) as e:
        sys.exit(f"Lỗi: {e}")
    print("Xong. Chạy: python brave_profile_manager.py")
