"""Đọc/ghi dữ liệu profile của Brave Portable (không phụ thuộc giao diện).

Brave giữ `Local State` trong bộ nhớ và ghi đè file khi đang chạy. Vì vậy:
- `profiles.json` (của trình quản lý) lưu tên, nhóm, ghi chú... và luôn ghi được.
- Tên chỉ được đồng bộ sang file của Brave khi Brave đã tắt.
"""
import json
import os
import shutil
import subprocess
import time
import uuid
from dataclasses import dataclass, field
from urllib.parse import urlsplit


class StoreError(Exception):
    """Lỗi có thông báo hiển thị được cho người dùng."""


@dataclass
class Profile:
    id: str
    name: str
    group: str = ""
    note: str = ""
    urls: list = field(default_factory=list)
    pinned: bool = False
    last_opened: float = 0.0


def parse_urls(text):
    """Mỗi dòng một địa chỉ. Chỉ nhận http/https để không lọt tham số dòng lệnh."""
    urls = []
    for raw in text.split():
        url = raw if "://" in raw else "https://" + raw
        try:
            parts = urlsplit(url)
            valid = parts.scheme in ("http", "https") and bool(parts.hostname)
        except ValueError:
            valid = False
        if not valid:
            raise StoreError(f"Địa chỉ không hợp lệ: {raw}")
        urls.append(url)
    return urls


def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        raise StoreError(f"Không đọc được {path}: {e}") from e
    if not isinstance(data, dict):
        raise StoreError(f"Nội dung không hợp lệ: {path}")
    return data


def _write_json(path, data, indent=None):
    """Ghi ra file tạm rồi thay thế, để mất điện giữa chừng không làm hỏng file."""
    tmp = f"{path}.{uuid.uuid4().hex[:8]}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=indent)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except OSError as e:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise StoreError(f"Không ghi được {path}: {e}") from e


class ProfileStore:
    def __init__(self, base_path):
        self.base = base_path
        self.data_dir = os.path.join(base_path, "Data")
        self.trash_dir = os.path.join(base_path, "Profile-Trash")
        self.local_state = os.path.join(self.data_dir, "Local State")
        self.meta_path = os.path.join(base_path, "profiles.json")
        self.launcher = os.path.join(base_path, "brave-portable.exe")

    # --- Trạng thái Brave ---
    def is_running(self):
        """Brave mở độc quyền `lockfile` khi dùng thư mục dữ liệu này."""
        try:
            with open(os.path.join(self.data_dir, "lockfile"), "r+b"):
                return False
        except FileNotFoundError:
            return False
        except OSError:
            return True

    # --- Dữ liệu riêng của trình quản lý ---
    def _meta(self):
        return _read_json(self.meta_path)

    def _save_meta(self, meta):
        _write_json(self.meta_path, meta, indent=2)

    def list(self):
        cache = _read_json(self.local_state).get("profile", {}).get("info_cache", {})
        meta = self._meta()
        # Profile mới tạo có thể chưa có trong Local State nếu Brave đang chạy.
        ids = list(cache) + [i for i, m in meta.items() if i not in cache and m.get("pending_name")]
        result = []
        for pid in ids:
            m = meta.get(pid, {})
            info = cache.get(pid, {})
            result.append(Profile(
                id=pid,
                name=m.get("pending_name") or info.get("name") or pid,
                group=m.get("group", ""),
                note=m.get("note", ""),
                urls=list(m.get("urls", [])),
                pinned=bool(m.get("pinned")),
                last_opened=max(m.get("last_opened", 0) or 0, info.get("active_time", 0) or 0),
            ))
        result.sort(key=lambda p: (not p.pinned, p.name.casefold()))
        return result

    def groups(self):
        return sorted({p.group for p in self.list() if p.group}, key=str.casefold)

    # --- Thay đổi ---
    def create(self, names, group="", note="", urls=()):
        names = [n.strip() for n in names if n.strip()]
        if not names:
            raise StoreError("Tên profile không được để trống.")
        meta = self._meta()
        ids = []
        for name in names:
            pid = f"Profile {uuid.uuid4().hex[:8]}"
            meta[pid] = {"pending_name": name, "group": group.strip(),
                         "note": note.strip(), "urls": list(urls)}
            ids.append(pid)
        self._save_meta(meta)
        self.sync()
        return ids

    def update(self, ids, **changes):
        """changes: name, group, note, urls, pinned."""
        name = changes.pop("name", None)
        if name is not None and not name.strip():
            raise StoreError("Tên profile không được để trống.")
        current = {p.id: p.name for p in self.list()}
        meta = self._meta()
        for pid in ids:
            m = meta.setdefault(pid, {})
            m.update(changes)
            if name is not None and name.strip() != current.get(pid):
                m["pending_name"] = name.strip()
        self._save_meta(meta)
        self.sync()

    def sync(self):
        """Đưa các tên đang chờ vào file của Brave. Trả về False nếu phải chờ Brave tắt."""
        meta = self._meta()
        pending = {i: m["pending_name"] for i, m in meta.items() if m.get("pending_name")}
        if not pending:
            return True
        if self.is_running():
            return False
        os.makedirs(self.data_dir, exist_ok=True)
        state = _read_json(self.local_state)
        cache = state.setdefault("profile", {}).setdefault("info_cache", {})
        for pid, name in pending.items():
            entry = cache.setdefault(pid, {})
            entry["name"] = name
            entry["is_using_default_name"] = False
            prefs_path = os.path.join(self.data_dir, pid, "Preferences")
            if os.path.exists(prefs_path):
                prefs = _read_json(prefs_path)
                prefs.setdefault("profile", {})["name"] = name
                _write_json(prefs_path, prefs)
        self._save_state(state)
        for pid in pending:
            del meta[pid]["pending_name"]
        self._save_meta(meta)
        return True

    def _save_state(self, state):
        if self.is_running():
            raise StoreError("Brave vừa được mở. Hãy đóng Brave rồi thử lại.")
        if os.path.exists(self.local_state):
            shutil.copy2(self.local_state, self.local_state + ".manager.bak")
        _write_json(self.local_state, state)

    def delete(self, ids):
        """Chuyển thư mục profile vào Profile-Trash, rồi gỡ khỏi danh sách."""
        if self.is_running():
            raise StoreError("Hãy đóng toàn bộ cửa sổ Brave trước khi xóa profile.")
        state = _read_json(self.local_state)
        meta = self._meta()
        names = {p.id: p.name for p in self.list()}
        section = state.get("profile", {})
        for pid in ids:
            # Chỉ nhận ID đã biết, là tên thư mục nằm trực tiếp trong Data.
            if pid not in names or pid in (".", "..") or os.path.basename(pid) != pid:
                raise StoreError(f"Profile không hợp lệ: {pid}")
        moved = []
        try:
            for pid in ids:
                src = os.path.join(self.data_dir, pid)
                if os.path.isdir(src):
                    os.makedirs(self.trash_dir, exist_ok=True)
                    dst = os.path.join(
                        self.trash_dir,
                        f"{time.strftime('%Y%m%d-%H%M%S')} {pid} {uuid.uuid4().hex[:4]}")
                    os.rename(src, dst)
                    moved.append((src, dst))
                section.get("info_cache", {}).pop(pid, None)
                for key in ("profiles_order", "last_active_profiles"):
                    if pid in section.get(key, []):
                        section[key].remove(pid)
                if section.get("last_used") == pid:
                    section.pop("last_used")
                meta.pop(pid, None)
            if state:
                self._save_state(state)
        except (OSError, StoreError) as e:
            for src, dst in reversed(moved):
                os.rename(dst, src)
            raise StoreError(f"Không xóa được, đã hoàn tác: {e}") from e
        self._save_meta(meta)

    # --- Mở ---
    def command(self, profile):
        return [self.launcher, f"--profile-directory={profile.id}", *profile.urls]

    def open(self, profile):
        if not os.path.exists(self.launcher):
            raise StoreError(f"Không tìm thấy {self.launcher}")
        self.sync()
        try:
            subprocess.Popen(self.command(profile), cwd=self.base)
        except OSError as e:
            raise StoreError(f"Không mở được Brave: {e}") from e
        meta = self._meta()
        meta.setdefault(profile.id, {})["last_opened"] = time.time()
        self._save_meta(meta)
