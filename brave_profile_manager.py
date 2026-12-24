"""Trình quản lý profile cho Brave Portable."""
import os
import sys
import time
import tkinter as tk
from tkinter import messagebox, ttk

from profile_store import ProfileStore, StoreError, parse_urls

BG, PANEL, FIELD = "#1e1f22", "#26282c", "#313338"
TEXT, MUTED, ACCENT = "#e8e8ea", "#a0a3aa", "#fb542b"
FONT = ("Segoe UI", 10)
ALL, NO_GROUP = "Tất cả nhóm", "Chưa có nhóm"
CONFIRM_OPEN = 6  # hỏi lại khi mở từ chừng này profile một lúc


def ago(ts):
    if not ts:
        return "Chưa mở"
    minutes = int(max(0, time.time() - ts) // 60)
    if minutes < 1:
        return "Vừa xong"
    if minutes < 60:
        return f"{minutes} phút trước"
    if minutes < 1440:
        return f"{minutes // 60} giờ trước"
    if minutes < 43200:
        return f"{minutes // 1440} ngày trước"
    return time.strftime("%d/%m/%Y", time.localtime(ts))


def apply_theme(root):
    root.configure(bg=BG)
    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(".", background=BG, foreground=TEXT, font=FONT, bordercolor=FIELD,
                lightcolor=FIELD, darkcolor=FIELD, troughcolor=BG, focuscolor=ACCENT)
    s.configure("Muted.TLabel", foreground=MUTED)
    s.configure("TButton", background=FIELD, padding=(12, 6), relief="flat")
    s.map("TButton", background=[("disabled", BG), ("active", "#3f4248")],
          foreground=[("disabled", "#6b6e75")])
    s.configure("Accent.TButton", background="#c73c17", foreground="white")
    s.map("Accent.TButton", background=[("disabled", BG), ("active", "#a83213")])
    for w in ("TEntry", "TCombobox"):
        s.configure(w, fieldbackground=FIELD, foreground=TEXT, insertcolor=TEXT,
                    arrowcolor=TEXT, background=FIELD, padding=5)
        s.map(w, bordercolor=[("focus", ACCENT)], fieldbackground=[("readonly", FIELD)],
              foreground=[("readonly", TEXT)])
    s.configure("Vertical.TScrollbar", background=FIELD, arrowcolor=MUTED)
    s.map("Vertical.TScrollbar", background=[("disabled", BG), ("active", "#3f4248")],
          arrowcolor=[("disabled", BG)])
    s.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT,
                rowheight=int(root.winfo_fpixels("24p")), borderwidth=0)
    s.map("Treeview", background=[("selected", "#5a3126")], foreground=[("selected", "white")])
    s.configure("Treeview.Heading", background=BG, foreground=MUTED, relief="flat", padding=5)
    s.map("Treeview.Heading", background=[("active", FIELD)])
    for opt, val in (("background", FIELD), ("foreground", TEXT),
                     ("selectBackground", "#5a3126"), ("selectForeground", "white")):
        root.option_add(f"*TCombobox*Listbox.{opt}", val)


class ProfileDialog(tk.Toplevel):
    """Tạo (một hoặc nhiều), sửa một, hoặc đổi nhóm cho nhiều profile."""

    def __init__(self, parent, title, groups, mode, on_save, profile=None, group=""):
        super().__init__(parent, bg=BG, padx=18, pady=14)
        self.title(title)
        self.transient(parent)
        self.resizable(False, False)
        self.on_save, self.mode = on_save, mode
        self.name = self.note = self.urls = None

        if mode == "create":
            self.name = self.text("Tên profile (mỗi dòng một profile)", 4)
        elif mode == "edit":
            self.name = self.entry("Tên profile", profile.name)
        self.label("Nhóm (để trống nếu không cần)")
        self.group = ttk.Combobox(self, values=groups, width=46)
        self.group.set(profile.group if profile else group)
        self.group.pack(fill="x")
        if mode != "group":
            self.note = self.entry("Ghi chú", profile.note if profile else "")
            self.urls = self.text("Trang mở sẵn (mỗi dòng một địa chỉ)", 3,
                                  "\n".join(profile.urls) if profile else "")

        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(16, 0))
        ttk.Button(bar, text="Lưu", style="Accent.TButton", command=self.save).pack(side="right")
        ttk.Button(bar, text="Hủy", command=self.destroy).pack(side="right", padx=8)
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Control-Return>", self.save)
        for w in (self.name, self.group, self.note):
            if w is not None and not isinstance(w, tk.Text):
                w.bind("<Return>", self.save)
        self.geometry(f"+{parent.winfo_rootx() + 60}+{parent.winfo_rooty() + 40}")
        self.grab_set()
        (self.name or self.group).focus_set()

    def label(self, text):
        ttk.Label(self, text=text, style="Muted.TLabel").pack(anchor="w", pady=(8, 3))

    def entry(self, label, value):
        self.label(label)
        w = ttk.Entry(self, font=FONT)
        w.insert(0, value)
        w.pack(fill="x")
        return w

    def text(self, label, height, value=""):
        self.label(label)
        w = tk.Text(self, height=height, width=48, bg=FIELD, fg=TEXT, insertbackground=TEXT,
                    font=FONT, relief="flat", padx=6, pady=5, highlightthickness=1,
                    highlightbackground=FIELD, highlightcolor=ACCENT)
        w.insert("1.0", value)
        # Tab chuyển ô thay vì chèn ký tự tab.
        w.bind("<Tab>", lambda e: (e.widget.tk_focusNext().focus_set(), "break")[1])
        w.pack(fill="x")
        return w

    def save(self, _event=None):
        try:
            values = {"group": self.group.get().strip()}
            if self.mode != "group":
                values["note"] = self.note.get().strip()
                values["urls"] = parse_urls(self.urls.get("1.0", "end"))
            if self.mode == "create":
                values["names"] = self.name.get("1.0", "end").splitlines()
            elif self.mode == "edit":
                values["name"] = self.name.get()
            self.on_save(values)
        except StoreError as e:
            messagebox.showerror("Chưa lưu được", str(e), parent=self)
        else:
            self.destroy()
        return "break"


class App(tk.Tk):
    def __init__(self, store):
        super().__init__()
        self.store, self.profiles, self.running = store, {}, None
        self.sort_key, self.sort_reverse = "name", False
        self.title("Quản lý profile Brave Portable")
        self.geometry("860x560")
        self.minsize(640, 380)
        apply_theme(self)
        self.build()
        self.reload()
        self.watch()

    # --- Bố cục ---
    def build(self):
        top = ttk.Frame(self, padding=(14, 14, 14, 8))
        top.pack(fill="x")
        ttk.Label(top, text="Tìm").pack(side="left", padx=(0, 8))
        self.query = tk.StringVar()
        self.query.trace_add("write", lambda *_: self.render())
        self.search = ttk.Entry(top, textvariable=self.query, font=FONT)
        self.search.pack(side="left", fill="x", expand=True)
        self.group = ttk.Combobox(top, state="readonly", width=18, values=[ALL])
        self.group.set(ALL)
        self.group.bind("<<ComboboxSelected>>", lambda e: self.render())
        self.group.pack(side="left", padx=8)
        ttk.Button(top, text="Thêm", command=self.add).pack(side="left")

        # Thanh dưới được xếp trước để không bị danh sách đẩy khuất khi cửa sổ nhỏ.
        self.status = ttk.Label(self, style="Muted.TLabel", padding=(14, 0, 14, 10))
        self.status.pack(side="bottom", fill="x")
        bar = ttk.Frame(self, padding=(14, 10))
        bar.pack(side="bottom", fill="x")
        self.buttons = {}
        for key, text, cmd in (("edit", "Sửa", self.edit), ("pin", "Ghim", self.pin),
                               ("delete", "Xóa", self.delete)):
            self.buttons[key] = ttk.Button(bar, text=text, command=cmd)
            self.buttons[key].pack(side="left", padx=(0, 8))
        self.buttons["open"] = ttk.Button(bar, text="Mở", style="Accent.TButton", command=self.open)
        self.buttons["open"].pack(side="right")

        body = ttk.Frame(self, padding=(14, 0))
        body.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(body, columns=("name", "group", "note", "last"), show="headings")
        for col, text, width in (("name", "Tên", 230), ("group", "Nhóm", 120),
                                 ("note", "Ghi chú", 270), ("last", "Mở gần nhất", 130)):
            self.tree.heading(col, text=text, anchor="w", command=lambda c=col: self.sort(c))
            self.tree.column(col, width=width, minwidth=80, stretch=col != "last")
        scroll = ttk.Scrollbar(body, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.empty = tk.Label(self.tree, bg=PANEL, fg=MUTED, font=("Segoe UI", 11))

        self.menu = tk.Menu(self, tearoff=False, bg=FIELD, fg=TEXT, activebackground="#5a3126",
                            activeforeground="white", font=FONT)
        for text, key, cmd in (("Mở", "Enter", self.open), ("Sửa", "F2", self.edit),
                               ("Ghim / bỏ ghim", "Ctrl+P", self.pin), ("Xóa", "Del", self.delete)):
            self.menu.add_command(label=text, accelerator=key, command=cmd)

        t = self.tree
        t.bind("<<TreeviewSelect>>", lambda e: self.update_actions())
        t.bind("<Double-1>", lambda e: self.open() if t.identify_row(e.y) else None)
        t.bind("<Return>", lambda e: self.open())
        t.bind("<F2>", lambda e: self.edit())
        t.bind("<Delete>", lambda e: self.delete())
        t.bind("<Control-a>", lambda e: t.selection_set(t.get_children()))
        t.bind("<Button-3>", self.popup)
        t.bind("<Key>", self.type_to_search)
        self.search.bind("<Return>", lambda e: self.open())
        self.search.bind("<Down>", lambda e: self.focus_list())
        self.search.bind("<Escape>", lambda e: self.query.set(""))
        self.bind("<Control-f>", lambda e: self.search.focus_set())
        self.bind("<Control-n>", lambda e: self.add())
        self.bind("<Control-p>", lambda e: self.pin())
        self.bind("<F5>", lambda e: self.reload())
        for n in range(1, 10):
            self.bind(f"<Control-Key-{n}>", lambda e, n=n: self.open_nth(n))
        self.search.focus_set()

    # --- Dữ liệu ---
    def reload(self, select=None):
        try:
            self.profiles = {p.id: p for p in self.store.list()}
        except StoreError as e:
            messagebox.showerror("Không đọc được dữ liệu", str(e), parent=self)
            return
        values = [ALL, *self.groups()]
        if any(not p.group for p in self.profiles.values()) and len(values) > 1:
            values.append(NO_GROUP)
        self.group["values"] = values
        if self.group.get() not in values:
            self.group.set(ALL)
        self.render(select)

    def groups(self):
        return sorted({p.group for p in self.profiles.values() if p.group}, key=str.casefold)

    def render(self, select=None):
        keep = set(self.tree.selection() if select is None else select)
        words = self.query.get().casefold().split()
        group = self.group.get()
        rows = [p for p in self.profiles.values()
                if (group == ALL or p.group == ("" if group == NO_GROUP else group))
                and all(w in f"{p.name} {p.group} {p.note}".casefold() for w in words)]
        key = {"last": lambda p: p.last_opened}.get(
            self.sort_key, lambda p: getattr(p, self.sort_key).casefold())
        rows.sort(key=key, reverse=self.sort_reverse)
        rows.sort(key=lambda p: not p.pinned)
        self.tree.delete(*self.tree.get_children())
        for p in rows:
            self.tree.insert("", "end", iid=p.id, values=(
                ("★ " if p.pinned else "") + p.name, p.group, p.note, ago(p.last_opened)))
        chosen = [p.id for p in rows if p.id in keep] or [p.id for p in rows[:1]]
        if chosen:
            self.tree.selection_set(chosen)
            self.tree.focus(chosen[0])
            self.tree.see(chosen[0])
            self.empty.place_forget()
        else:
            self.empty["text"] = ("Không có profile nào khớp." if self.profiles
                                  else "Chưa có profile. Bấm Thêm để tạo.")
            self.empty.place(relx=0.5, rely=0.45, anchor="center")
        self.update_actions()

    def sort(self, col):
        # Lần mở gần nhất: bấm lần đầu đưa mới nhất lên trước.
        self.sort_reverse = not self.sort_reverse if col == self.sort_key else col == "last"
        self.sort_key = col
        self.render()

    def selected(self):
        return [self.profiles[i] for i in self.tree.selection() if i in self.profiles]

    def update_actions(self):
        chosen = self.selected()
        n = len(chosen)
        for b in self.buttons.values():
            b.state(["!disabled" if n else "disabled"])
        self.buttons["open"]["text"] = f"Mở {n} profile" if n > 1 else "Mở"
        self.buttons["edit"]["text"] = "Đổi nhóm" if n > 1 else "Sửa"
        self.buttons["pin"]["text"] = "Bỏ ghim" if n and all(p.pinned for p in chosen) else "Ghim"
        shown = len(self.tree.get_children())
        self.status["text"] = (
            f"{shown}/{len(self.profiles)} profile  ·  "
            + ("Brave đang chạy: tên mới sẽ hiện trong Brave sau khi đóng nó"
               if self.running else "Brave đang tắt"))

    def watch(self):
        """Theo dõi Brave mở/tắt; khi vừa tắt thì đồng bộ các tên đang chờ."""
        running = self.store.is_running()
        if running != self.running:
            first, self.running = self.running is None, running
            if not running:
                self.run(self.store.sync)
            if first:
                self.update_actions()
            elif self.grab_current() is None:
                self.reload()
        self.after(1500, self.watch)

    def run(self, fn, *args, **kwargs):
        try:
            fn(*args, **kwargs)
            return True
        except StoreError as e:
            messagebox.showerror("Có lỗi", str(e), parent=self)
            return False

    # --- Thao tác ---
    def open(self):
        chosen = self.selected()
        if not chosen:
            return
        if len(chosen) >= CONFIRM_OPEN and not messagebox.askyesno(
                "Mở nhiều profile", f"Mở cùng lúc {len(chosen)} profile?", parent=self):
            return
        self.open_queue(chosen)

    def open_queue(self, queue):
        """Mở lần lượt; chờ Brave khởi động xong rồi mới gửi profile kế tiếp."""
        if not self.run(self.store.open, queue[0]):
            return
        self.reload()
        if len(queue) > 1:
            self.wait_then_open(queue[1:], tries=40)

    def wait_then_open(self, queue, tries):
        if self.store.is_running():
            self.after(400, self.open_queue, queue)
        elif tries:
            self.after(500, self.wait_then_open, queue, tries - 1)
        else:
            messagebox.showerror("Có lỗi", "Brave không khởi động được nên các profile "
                                 "còn lại chưa được mở.", parent=self)

    def open_nth(self, n):
        rows = self.tree.get_children()
        if n <= len(rows):
            self.tree.selection_set(rows[n - 1])
            self.open()

    def add(self):
        def save(v):
            ids = self.store.create(**v)
            self.query.set("")
            self.group.set(ALL)
            self.reload(ids)
        current = self.group.get()
        ProfileDialog(self, "Thêm profile", self.groups(), "create", save,
                      group="" if current in (ALL, NO_GROUP) else current)

    def edit(self):
        chosen = self.selected()
        if not chosen:
            return
        ids = [p.id for p in chosen]

        def save(v):
            self.store.update(ids, **v)
            self.reload(ids)
        if len(chosen) == 1:
            ProfileDialog(self, "Sửa profile", self.groups(), "edit", save, chosen[0])
        else:
            ProfileDialog(self, f"Đổi nhóm {len(chosen)} profile", self.groups(), "group", save)

    def pin(self):
        chosen = self.selected()
        if chosen and self.run(self.store.update, [p.id for p in chosen],
                               pinned=not all(p.pinned for p in chosen)):
            self.reload()

    def delete(self):
        chosen = self.selected()
        if not chosen:
            return
        names = "\n".join(f"• {p.name}" for p in chosen[:10])
        if len(chosen) > 10:
            names += f"\n… và {len(chosen) - 10} profile khác"
        if messagebox.askyesno(
                "Xóa profile", f"Xóa {len(chosen)} profile?\n\n{names}\n\nDữ liệu được chuyển vào "
                "thư mục Profile-Trash. Tự xóa thư mục đó để lấy lại dung lượng.",
                icon="warning", default="no", parent=self):
            self.run(self.store.delete, [p.id for p in chosen])
            self.reload()

    def popup(self, event):
        row = self.tree.identify_row(event.y)
        if row:
            if row not in self.tree.selection():
                self.tree.selection_set(row)
            self.menu.tk_popup(event.x_root, event.y_root)

    def focus_list(self):
        self.tree.focus_set()
        return "break"

    def type_to_search(self, event):
        """Gõ chữ khi đang ở danh sách thì chuyển thẳng sang ô tìm."""
        if event.char.isprintable() and event.char.strip() and not event.state & 0x4:
            self.search.focus_set()
            self.search.insert("end", event.char)
            self.search.icursor("end")
            return "break"


def base_path():
    # Khi đóng gói bằng PyInstaller, __file__ trỏ vào thư mục tạm.
    return os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))


if __name__ == "__main__":
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    App(ProfileStore(base_path())).mainloop()
