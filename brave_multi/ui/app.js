const TOKEN = new URLSearchParams(location.search).get("k") ?? "";
const COLORS = ["#ff6b57", "#ffb02e", "#ffe066", "#7bd88f", "#2dc4a5", "#5cc8ff", "#7c8cff", "#c792ea", "#ff8fb8", "#b8c0cc"];
const EMOJIS = [..."🦊🐼🐸🐙🦁🐳🦉🐝🌵🍀🍉🍩🚀🎧🎮🎬📚💼🛒💬🏦⚽🎨🧪"];
const LANGS = [["", "Theo máy tính"], ["vi", "Tiếng Việt"], ["en-US", "English (US)"], ["en-GB", "English (UK)"],
  ["ja", "日本語"], ["ko", "한국어"], ["zh-CN", "中文 (简体)"], ["zh-TW", "中文 (繁體)"], ["th", "ไทย"], ["id", "Bahasa Indonesia"],
  ["fr", "Français"], ["de", "Deutsch"], ["es", "Español"], ["pt-BR", "Português (Brasil)"], ["ru", "Русский"]];
const PAGES = { profiles: "Tất cả profile", extensions: "Extension", trash: "Thùng rác", performance: "Hiệu năng" };
const MODES = { light: "Nhẹ", balanced: "Cân bằng", full: "Đầy đủ" };
const MOTIONS = { full: "Đầy đủ", reduced: "Nhanh gọn", off: "Tắt" };

const $ = (id) => document.getElementById(id);
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const byName = new Intl.Collator("vi", { numeric: true, sensitivity: "base" }).compare;
const selected = new Set(), busy = new Set(), cards = new Map(), queue = [];
let state = null, seen = "", page = "profiles", group = null, opening = false, offering = false;

// --- Tiện ích ---
function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props ?? {})) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key === "vars") for (const [k, v] of Object.entries(value)) el.style.setProperty(k, v);
    else if (key in el && typeof value !== "string") el[key] = value;
    else el.setAttribute(key, value);
  }
  el.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return el;
}

function toast(text, bad = false) {
  const el = h("div", { class: bad ? "toast bad" : "toast" }, text);
  // Hộp thoại modal che mọi thứ khác, nên thông báo phải nằm trong lớp trên cùng.
  const box = $("toasts");
  box.popover = "manual";
  if (box.matches(":popover-open")) box.hidePopover();
  box.append(el);
  box.showPopover();
  setTimeout(() => { el.remove(); if (!box.children.length) box.hidePopover(); }, bad ? 6500 : 2600);
}

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(path, { ...options, headers: { "X-Token": TOKEN } });
  } catch {
    throw new Error("Mất kết nối với phần mềm. Hãy đóng cửa sổ này và mở lại.");
  }
  const data = await response.json();
  if (!response.ok) throw new Error(data.error);
  return data;
}
const call = async (name, args = {}) => (await request("/api/" + name, { method: "POST", body: JSON.stringify(args) })).result;

/** Chạy thao tác, báo lỗi nếu có, rồi làm mới. Trả về true khi thành công. */
async function act(fn, done) {
  let ok = true;
  try { await fn(); if (done) toast(done); } catch (e) { ok = false; toast(e.message, true); }
  await refresh();
  return ok;
}

function ago(seconds) {
  if (!seconds) return "Chưa mở";
  const minutes = Math.floor(Math.max(0, Date.now() / 1000 - seconds) / 60);
  if (minutes < 1) return "Vừa mở";
  if (minutes < 60) return `${minutes} phút trước`;
  if (minutes < 1440) return `${Math.floor(minutes / 60)} giờ trước`;
  if (minutes < 43200) return `${Math.floor(minutes / 1440)} ngày trước`;
  return new Date(seconds * 1000).toLocaleDateString("vi");
}

const face = (p) => p.avatar
  ? h("img", { src: `/avatar/${p.id}?k=${TOKEN}&v=${p.avatar}`, alt: "" })
  : p.emoji || [...(p.name || "?")][0].toLocaleUpperCase("vi");

const find = (id) => state.profiles.find((p) => p.id === id);
const groupsOf = () => [...new Set(state.profiles.map((p) => p.group).filter(Boolean))].sort(byName);

function visible() {
  const words = $("search").value.toLocaleLowerCase("vi").split(/\s+/).filter(Boolean), key = $("sort").value;
  return state.profiles
    .filter((p) => (group === null || p.group === group)
      && words.every((w) => `${p.name} ${p.group} ${p.mark} ${p.note}`.toLocaleLowerCase("vi").includes(w)))
    .sort((a, b) => b.pinned - a.pinned || (key === "name" ? 0 : b[key] - a[key]) || byName(a.name, b.name));
}

// --- Hộp hỏi ---
function ask({ title, text, ok, danger, input }) {
  const box = $("ask");
  return new Promise((resolve) => {
    const field = input && h("input", { "aria-label": title, value: input.value ?? "", placeholder: input.placeholder, list: input.list });
    box.replaceChildren(h("form", { method: "dialog", onsubmit: () => { box.returnValue = "ok"; } },
      h("h2", {}, title), text && h("p", {}, text), field,
      h("div", { class: "foot" },
        h("button", { type: "button", class: "btn", onclick: () => box.close("") }, "Hủy"),
        h("button", { class: danger ? "btn danger" : "btn primary", value: "ok" }, ok))));
    box.returnValue = "";
    box.onclose = () => resolve(box.returnValue === "ok" ? (field ? field.value : true) : null);
    box.showModal();
    field?.select();
  });
}

// --- Thao tác trên profile ---
async function open(ids) {
  const fresh = ids.filter((id) => !find(id).running && !busy.has(id));
  const running = ids.filter((id) => find(id).running);
  if (running.length) act(async () => { for (const id of running) await call("open", { id }); });
  if (!fresh.length) return;
  try {
    const { low, free_gb } = await call("memory", { count: fresh.length + queue.length });
    if ((low || fresh.length >= state.performance.plan.confirm_at) && !await ask({
      title: fresh.length > 1 ? `Mở ${fresh.length} profile?` : "Máy sắp hết bộ nhớ",
      text: low ? `Máy chỉ còn ${free_gb.toLocaleString("vi")} GB RAM trống. Mở thêm có thể làm máy chậm. Hãy đóng bớt profile nếu được.`
        : "Mỗi profile là một Brave riêng nên sẽ dùng khá nhiều bộ nhớ.",
      ok: "Mở",
    })) return;
  } catch (e) { return toast(e.message, true); }
  fresh.forEach((id) => busy.add(id));
  queue.push(...fresh);
  render();
  openQueue();
}

/** Mở lần lượt. Máy yếu hoặc ổ HDD thì chờ profile trước chạy xong và nghỉ một chút. */
async function openQueue() {
  if (opening) return;
  opening = true;
  while (queue.length) {
    const id = queue.shift(), gap = state.performance.plan.gap_ms;
    if (!find(id)) continue;
    try { await call("open", { id }); } catch (e) { toast(e.message, true); busy.delete(id); render(); continue; }
    // Bỏ trạng thái chờ khi Brave đã hiện, hoặc sau 12 giây nếu nó không khởi động được.
    setTimeout(() => { busy.delete(id); render(); }, 12000);
    if (!gap || !queue.length) continue;
    for (let i = 0; i < 25 && !find(id)?.running && !state.crashed.includes(id); i++) { await wait(400); await refresh(); }
    await wait(gap);
  }
  opening = false;
  await refresh();
}
function dequeue(ids) {
  for (const id of ids) {
    const at = queue.indexOf(id);
    if (at >= 0) { queue.splice(at, 1); busy.delete(id); }
  }
}
function close(ids) {
  dequeue(ids);
  render();
  return act(async () => { for (const id of ids) await call("close", { id }); });
}

/** Brave tự tắt ngay sau khi mở: hỏi có bật chế độ tương thích không. */
async function offerCompat() {
  if (offering || document.querySelector("dialog[open]")) return;
  offering = true;
  const ids = state.crashed.filter((id) => find(id)), names = ids.map((id) => find(id).name).join(", ");
  ids.forEach((id) => busy.delete(id));
  render();
  try {
    await call("dismiss");
    if (state.performance.settings.compat) toast(`${names} tự tắt ngay sau khi mở, dù đã bật chế độ tương thích. Hãy chạy update.cmd để cập nhật Brave.`, true);
    else if (await ask({ title: "Brave không chạy được", text: `${names} tự tắt ngay sau khi mở. Lỗi này thường do card đồ họa. Bật chế độ tương thích rồi mở lại?`, ok: "Bật và mở lại" })) {
      await call("performance", { changes: { compat: true } });
      await refresh();
      await open(ids.filter((id) => find(id)));
    }
  } catch (e) { toast(e.message, true); }
  offering = false;
}

async function trash(ids) {
  const names = ids.map((id) => find(id).name);
  const text = `${names.slice(0, 6).join(", ")}${names.length > 6 ? ` và ${names.length - 6} profile khác` : ""}. Bạn có thể khôi phục từ Thùng rác.`;
  if (!await ask({ title: ids.length > 1 ? `Xóa ${ids.length} profile?` : "Xóa profile?", text, ok: "Xóa", danger: true })) return;
  dequeue(ids);
  if (await act(async () => { for (const id of ids) await call("trash", { id }); }, "Đã chuyển vào Thùng rác")) selected.clear();
  render();
}

function openMenu(p, button) {
  const item = (text, fn) => h("button", { onclick: () => { menu.hidePopover(); fn(); } }, text);
  const menu = h("div", { class: "menu", popover: "auto" },
    item("Sửa", () => edit(p)),
    item(p.pinned ? "Bỏ ghim" : "Ghim lên đầu", () => act(() => call("update", { ids: [p.id], changes: { pinned: !p.pinned } }))),
    item("Nhân bản thiết lập", () => act(() => call("duplicate", { id: p.id }), "Đã nhân bản, không gồm tài khoản")),
    item("Xóa", () => trash([p.id])));
  menu.addEventListener("toggle", (e) => { if (e.newState === "closed") menu.remove(); });
  document.body.append(menu);
  menu.showPopover();
  const at = button.getBoundingClientRect();
  menu.style.left = `${Math.max(8, at.right - menu.offsetWidth)}px`;
  menu.style.top = `${Math.min(at.bottom + 4, innerHeight - menu.offsetHeight - 8)}px`;
  menu.firstChild.focus();
}

// --- Vẽ màn hình ---
function card(p) {
  const waiting = busy.has(p.id) && !p.running;
  const toggle = (e) => { e.target.checked ? selected.add(p.id) : selected.delete(p.id); render(); };
  const chips = [p.proxy && "Proxy", p.lang && (LANGS.find(([code]) => code === p.lang)?.[1] ?? p.lang), p.note].filter(Boolean);
  return h("article", {
    class: ["card", p.running && "running", waiting && "busy", selected.has(p.id) && "selected"].filter(Boolean).join(" "),
    vars: { "--c": p.color, "view-transition-name": "p" + p.id },
    ondblclick: (e) => { if (!e.target.closest("button, input")) open([p.id]); },
  },
  h("input", { type: "checkbox", class: "pick", checked: selected.has(p.id), "aria-label": `Chọn ${p.name}`, onchange: toggle }),
  h("button", { class: "dots", "aria-label": `Tùy chọn cho ${p.name}`, onclick: (e) => openMenu(p, e.currentTarget) }, "⋯"),
  h("div", { class: "avatar" }, face(p), p.mark && h("span", { class: "mark", title: p.mark }, p.mark)),
  h("h3", { title: p.name }, p.pinned ? "★ " : "", p.name),
  h("p", { class: p.running ? "meta live" : "meta" }, p.running ? "Đang chạy" : [p.group, ago(p.last_opened)].filter(Boolean).join(" · ")),
  h("div", { class: "chips" }, chips.map((c) => h("span", { class: "chip", title: c === "Proxy" ? p.proxy : c }, c))),
  h("div", { class: "actions" }, p.running
    ? [h("button", { class: "btn", onclick: () => act(() => call("open", { id: p.id })) }, "Tới cửa sổ"),
      h("button", { class: "btn", onclick: () => close([p.id]) }, "Đóng")]
    : h("button", { class: "btn primary", disabled: waiting, onclick: () => open([p.id]) }, waiting ? "Đang mở…" : "Mở")));
}

function empty(title, text, button) {
  return h("div", { class: "empty" }, h("img", { class: "orbit", src: "/icon.svg", alt: "" }), h("b", {}, title), h("p", {}, text), button);
}

function drawProfiles(view) {
  const list = visible();
  if (!list.length) {
    cards.clear();
    view.replaceChildren(state.profiles.length
      ? empty("Không có profile nào khớp", "Thử từ khóa khác hoặc chọn nhóm khác.")
      : empty("Tạo profile đầu tiên", "Mỗi profile là một Brave riêng, có tài khoản, cookie và extension tách biệt hoàn toàn.",
        h("button", { class: "btn primary", onclick: () => edit(null) }, "Tạo profile")));
    return;
  }
  let grid = view.querySelector(".grid");
  if (!grid) { cards.clear(); grid = h("div", { class: "grid" }); view.replaceChildren(grid); }
  grid.classList.toggle("picking", selected.size > 0);
  // Chỉ dựng lại những thẻ thực sự đổi, để animation và vị trí focus không bị ngắt.
  const ids = new Set(list.map((p) => p.id));
  for (const [id, old] of cards) if (!ids.has(id)) { old.el.remove(); cards.delete(id); }
  let fresh = 0;
  list.forEach((p, i) => {
    const sig = JSON.stringify([p, busy.has(p.id), selected.has(p.id), ago(p.last_opened)]), old = cards.get(p.id);
    let el = old?.el;
    if (old?.sig !== sig) {
      el = card(p);
      if (old) {
        const focused = [...old.el.querySelectorAll("button, input")].indexOf(document.activeElement);
        old.el.replaceWith(el);
        if (focused >= 0) el.querySelectorAll("button, input")[focused]?.focus();
      } else {
        el.classList.add("enter");
        el.style.setProperty("--i", Math.min(fresh++, 14));
      }
      cards.set(p.id, { el, sig });
    }
    if (grid.children[i] !== el) grid.insertBefore(el, grid.children[i] ?? null);
  });
}

async function uploadExtension(file) {
  toast("Đang cài extension…");
  await act(() => request("/api/ext_upload", { method: "POST", body: file }), "Đã thêm. Có hiệu lực khi mở lại profile.");
}

function drawExtensions(view) {
  const link = h("input", { placeholder: "Dán liên kết Chrome Web Store", "aria-label": "Liên kết extension", required: true });
  const add = h("button", { class: "btn primary" }, "Thêm");
  const file = h("input", { type: "file", accept: ".crx,.zip", hidden: true, onchange: () => file.files[0] && uploadExtension(file.files[0]) });
  const submit = async (e) => {
    e.preventDefault();
    add.disabled = true; add.textContent = "Đang tải…";
    await act(() => call("ext_add", { link: link.value }), "Đã thêm. Có hiệu lực khi mở lại profile.");
    seen = ""; await refresh();
  };
  view.replaceChildren(
    h("p", { class: "lead" }, "Thêm một lần, mọi profile đều có. Dữ liệu của extension vẫn tách riêng theo từng profile. Muốn tắt ở một profile, mở phần Sửa của profile đó."),
    h("form", { class: "adder", onsubmit: submit }, link, add, h("button", { type: "button", class: "btn", onclick: () => file.click() }, "Chọn file"), file),
    state.extensions.length ? h("div", { class: "rows" }, state.extensions.map((e) => h("div", { class: "row" },
      h("div", { class: "tile" }, e.icon ? h("img", { src: `/exticon/${e.id}?k=${TOKEN}&v=${e.version}`, alt: "" }) : e.name[0]),
      h("div", {}, h("b", {}, e.name), h("small", {}, `Phiên bản ${e.version}`)),
      e.source === "store" && h("button", { class: "btn", onclick: (ev) => { ev.target.disabled = true; act(() => call("ext_add", { link: e.id }), "Đã cập nhật").then(() => { ev.target.disabled = false; }); } }, "Cập nhật"),
      h("button", { class: "btn danger", onclick: async () => {
        if (await ask({ title: `Gỡ ${e.name}?`, text: "Extension sẽ biến mất khỏi mọi profile.", ok: "Gỡ", danger: true })) act(() => call("ext_remove", { id: e.id }), "Đã gỡ");
      } }, "Gỡ")))) : empty("Chưa có extension chung", "Dán liên kết từ Chrome Web Store, hoặc kéo file .crx hay .zip vào đây."));
}

function drawTrash(view) {
  view.replaceChildren(state.trash.length ? h("div", { class: "rows" }, state.trash.map((p) => h("div", { class: "row" },
    h("div", { class: "tile", vars: { "--c": p.color } }, face({ ...p, avatar: 0 })),
    h("div", {}, h("b", {}, p.name)),
    h("button", { class: "btn", onclick: () => act(() => call("restore", { id: p.id }), "Đã khôi phục") }, "Khôi phục"),
    h("button", { class: "btn danger", onclick: async () => {
      if (await ask({ title: `Xóa vĩnh viễn ${p.name}?`, text: "Cookie, mật khẩu và lịch sử của profile này sẽ mất và không thể lấy lại.", ok: "Xóa vĩnh viễn", danger: true })) act(() => call("purge", { id: p.id }), "Đã xóa vĩnh viễn");
    } }, "Xóa vĩnh viễn")))) : empty("Thùng rác trống", "Profile đã xóa sẽ nằm ở đây để bạn khôi phục khi cần."));
}

function drawPerformance(view) {
  const { settings, plan, machine } = state.performance, focused = document.activeElement?.id;
  const save = (changes) => act(() => call("performance", { changes }));
  const choice = (field, title, options, hint) => h("fieldset", { class: "choice" },
    h("legend", {}, title),
    options.map(([value, text, about]) => h("label", {},
      h("input", { type: "radio", name: field, id: `${field}-${value}`, checked: settings[field] === value, onchange: () => save({ [field]: value }) }),
      h("span", {}, h("b", {}, text), about && h("small", {}, about)))),
    hint && h("p", { class: "hint" }, hint));
  const sleeping = { 1: "bật mức vừa", 2: "bật mức tối đa" }[plan.sleep] ?? "để Brave tự quyết";
  view.replaceChildren(h("div", { class: "settings" },
    h("p", { class: "lead" }, `Máy này có ${machine.ram_gb} GB RAM, bộ xử lý ${machine.threads} luồng${machine.hdd ? ", dữ liệu nằm trên ổ HDD" : ""}. `
      + `Đang dùng mức ${MODES[plan.mode]}. Thay đổi có hiệu lực với profile ở lần mở sau.`),
    choice("mode", "Mức tối ưu", [
      ["auto", "Tự động theo máy", "Tự tính lại khi chuyển sang máy khác."],
      ["light", MODES.light, "Cho máy yếu, từ 8 GB RAM trở xuống."],
      ["balanced", MODES.balanced, "Cho máy tầm trung, khoảng 16 GB RAM."],
      ["full", MODES.full, "Cho máy mạnh, giữ nguyên cài đặt của Brave."]]),
    choice("animation", "Hiệu ứng chuyển động", [
      ["auto", "Theo mức tối ưu", `Hiện là ${MOTIONS[plan.animation]}.`],
      ["full", MOTIONS.full], ["reduced", MOTIONS.reduced], ["off", MOTIONS.off]],
      "Áp dụng cho cả cửa sổ này và Brave. Khi tắt, trang web biết bạn chọn giảm chuyển động."),
    choice("sleep", "Cho tab lâu không dùng ngủ", [
      ["auto", "Theo mức tối ưu", `Hiện là ${sleeping}.`],
      ["on", "Bật", "Trả lại RAM. Tab tải lại khi bạn quay lại."],
      ["brave", "Để Brave tự quyết", "Dùng cài đặt có sẵn trong Brave."]]),
    h("fieldset", { class: "choice" }, h("legend", {}, "Khi Brave bị lỗi hình"),
      h("label", {}, h("input", { type: "checkbox", id: "compat", checked: settings.compat, onchange: (e) => save({ compat: e.target.checked }) }),
        h("span", {}, h("b", {}, "Chế độ tương thích"), h("small", {}, "Không dùng card đồ họa. Chỉ bật khi Brave đen màn hình hoặc tự tắt."))))));
  if (focused && view.querySelector("#" + CSS.escape(focused))) $(focused).focus();
}

function drawSide() {
  const go = (to, name = null) => () => { page = to; group = name; selected.clear(); render(true); $("view").scrollTop = 0; };
  const link = (text, count, current, fn) => h("button", { "aria-current": String(current), onclick: fn }, h("span", {}, text), h("span", { class: "count" }, String(count)));
  const counts = { profiles: state.profiles.length, extensions: state.extensions.length, trash: state.trash.length, performance: MODES[state.performance.plan.mode] };
  $("nav").replaceChildren(...Object.entries(PAGES).map(([id, text]) => link(text, counts[id], page === id && group === null, go(id))));
  $("groups").replaceChildren(...groupsOf().map((g) => link(g, state.profiles.filter((p) => p.group === g).length, group === g, go("profiles", g))));
  document.querySelector(".side h2").hidden = !groupsOf().length;
  $("version").textContent = state.brave ? `Brave ${state.brave.split(".").slice(1).join(".")}` : "";
}

function drawBulk() {
  const ids = [...selected], bar = $("bulk");
  bar.classList.toggle("on", ids.length > 0);
  bar.inert = !ids.length;
  if (!ids.length) return;
  const set = async (field, title, placeholder) => {
    const value = await ask({ title, text: "Để trống để bỏ.", ok: "Áp dụng", input: { placeholder } });
    if (value !== null) act(() => call("update", { ids, changes: { [field]: value } }), "Đã cập nhật");
  };
  bar.replaceChildren(h("b", {}, `Đã chọn ${ids.length}`),
    h("button", { class: "btn primary", onclick: () => open(ids.filter((id) => !find(id).running)) }, "Mở"),
    h("button", { class: "btn", onclick: () => close(ids) }, "Đóng"),
    h("button", { class: "btn", onclick: () => set("group", "Đổi nhóm", "Tên nhóm") }, "Nhóm"),
    h("button", { class: "btn", onclick: () => set("mark", "Đổi nhãn", "Ví dụ: Chính") }, "Nhãn"),
    h("button", { class: "btn danger", onclick: () => trash(ids) }, "Xóa"),
    h("button", { class: "btn", onclick: () => { visible().forEach((p) => selected.add(p.id)); render(); } }, "Chọn hết"),
    h("button", { class: "btn", onclick: () => { selected.clear(); render(); } }, "Bỏ chọn"));
}

function draw() {
  if (group !== null && !groupsOf().includes(group)) group = null;
  for (const id of [...selected]) if (!find(id)) selected.delete(id);
  for (const id of [...busy]) if (find(id)?.running) busy.delete(id);
  drawSide();
  $("title").textContent = group ?? PAGES[page];
  for (const id of ["search", "sort", "tile", "add"]) $(id).hidden = page !== "profiles";
  $("tile").hidden ||= state.profiles.filter((p) => p.running).length < 2;
  ({ profiles: drawProfiles, extensions: drawExtensions, trash: drawTrash, performance: drawPerformance })[page]($("view"));
  drawBulk();
}
function render(animate = false) {
  if (!state) return;
  document.documentElement.dataset.motion = state.performance.plan.animation;
  if (animate && state.performance.plan.animation !== "off" && document.startViewTransition && !document.hidden) document.startViewTransition(draw);
  else draw();
}

// --- Tạo và sửa ---
async function shrink(file) {
  const bitmap = await createImageBitmap(file).catch(() => { throw new Error("Không đọc được ảnh này."); });
  const side = Math.min(bitmap.width, bitmap.height), size = Math.min(256, side), canvas = h("canvas", { width: size, height: size });
  canvas.getContext("2d").drawImage(bitmap, (bitmap.width - side) / 2, (bitmap.height - side) / 2, side, side, 0, 0, size, size);
  return canvas.toDataURL("image/png");
}

function edit(p) {
  const box = $("editor"), form = h("form", { novalidate: true });
  const value = p ?? { name: "", group: group ?? "", mark: "", note: "", color: COLORS[state.profiles.length % COLORS.length], emoji: "", urls: [], proxy: "", lang: "", ext_off: [], avatar: 0 };
  let color = value.color, emoji = value.emoji, image; // image: undefined = giữ nguyên, null = bỏ ảnh
  const input = (props) => h("input", { autocomplete: "off", spellcheck: "false", ...props });
  const label = (text, field, hint) => h("label", {}, h("span", {}, text), field, hint && h("small", { class: "hint" }, hint));

  const name = p ? input({ value: p.name, maxlength: "80" }) : h("textarea", { rows: "2", spellcheck: "false", placeholder: "Ví dụ: Cửa hàng 1" });
  const groupField = input({ value: value.group, list: "group-list" }), mark = input({ value: value.mark, placeholder: "Ví dụ: Chính" });
  const note = h("textarea", { rows: "2" }, value.note), urls = h("textarea", { rows: "2", spellcheck: "false", placeholder: "https://…" }, value.urls.join("\n"));
  const proxy = input({ value: value.proxy, placeholder: "socks5://máy-chủ:cổng" });
  const lang = h("select", {}, LANGS.map(([code, text]) => h("option", { value: code, selected: code === value.lang }, text)));
  const extensions = state.extensions.map((e) => [e.id, h("input", { type: "checkbox", checked: !value.ext_off.includes(e.id) }), e.name]);
  const error = h("span", { class: "error", role: "alert" });
  const save = h("button", { class: "btn primary" }, p ? "Lưu" : "Tạo");

  const preview = h("div", { class: "avatar" }), swatches = h("div", { class: "swatches" }), emojis = h("div", { class: "emojis" });
  const picker = h("input", { type: "color", value: color, "aria-label": "Màu khác", oninput: (e) => { color = e.target.value; paint(); } });
  const removeImage = h("button", { type: "button", class: "btn", onclick: () => { image = null; paint(); } }, "Bỏ ảnh");
  const setImage = async (f) => { try { if (f) { image = await shrink(f); paint(); } } catch (e) { toast(e.message, true); } };
  const file = h("input", { type: "file", accept: "image/*", hidden: true, onchange: () => setImage(file.files[0]) });
  swatches.append(...COLORS.map((c, i) => h("button", { type: "button", "data-v": c, "aria-label": `Màu ${i + 1}`, vars: { background: c }, onclick: () => { color = c; picker.value = c; paint(); } })), picker);
  emojis.append(...["", ...EMOJIS].map((e) => h("button", { type: "button", "data-v": e, "aria-label": e || "Dùng chữ cái đầu", onclick: () => { emoji = e; if (p?.avatar || image) image = null; paint(); } }, e || "Aa")));

  function paint() {
    const kept = image === undefined && value.avatar;
    preview.style.setProperty("--c", color);
    preview.replaceChildren(image ? h("img", { src: image, alt: "" }) : face({ ...value, name: name.value.trim(), emoji, avatar: kept }));
    removeImage.hidden = !(image || kept);
    for (const [el, now] of [[swatches, color], [emojis, image || kept ? null : emoji]])
      for (const b of el.querySelectorAll("button")) b.setAttribute("aria-pressed", String(b.dataset.v === now));
  }
  name.addEventListener("input", paint);

  form.append(h("div", { class: "fields" },
    h("h2", {}, p ? "Sửa profile" : "Tạo profile"),
    h("div", { class: "look" }, preview, h("div", {}, h("button", { type: "button", class: "btn", onclick: () => file.click() }, "Chọn ảnh"), removeImage, file)),
    h("div", { class: "field" }, h("span", {}, "Biểu tượng"), emojis),
    h("div", { class: "field" }, h("span", {}, "Màu"), swatches),
    label("Tên", name, !p && "Mỗi dòng tạo một profile."),
    h("div", { class: "two" }, label("Nhóm", groupField), label("Nhãn trên thẻ", mark)),
    h("datalist", { id: "group-list" }, groupsOf().map((g) => h("option", { value: g }))),
    label("Ghi chú", note, "Không ghi mật khẩu ở đây, ghi chú không được mã hóa."),
    label("Trang mở sẵn", urls, "Mỗi dòng một địa chỉ."),
    h("div", { class: "two" }, label("Proxy", proxy), label("Ngôn ngữ", lang)),
    extensions.length > 0 && h("div", { class: "field" }, h("span", {}, "Extension chung"), extensions.map(([, box, text]) => h("label", { class: "check" }, box, h("span", {}, text)))),
    p?.running && h("p", { class: "hint" }, "Profile đang chạy. Proxy, ngôn ngữ và extension có hiệu lực ở lần mở sau.")),
  h("div", { class: "foot" }, error, h("button", { type: "button", class: "btn", onclick: () => box.close() }, "Hủy"), save));

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fields = { group: groupField.value, mark: mark.value, note: note.value, color, emoji, lang: lang.value, proxy: proxy.value,
      urls: urls.value.split("\n"), ext_off: extensions.filter(([, box]) => !box.checked).map(([id]) => id) };
    save.disabled = true; error.textContent = "";
    try {
      const ids = p ? [p.id] : await call("create", { names: name.value.split("\n"), fields });
      if (p) await call("update", { ids, changes: { ...fields, name: name.value } });
      if (image !== undefined && (image || p)) for (const id of ids) await call("avatar", { id, data: image && image.split(",")[1] });
      box.close();
      toast(p ? "Đã lưu" : `Đã tạo ${ids.length} profile`);
      await refresh();
    } catch (err) { error.textContent = err.message; }
    save.disabled = false;
  });
  form.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.ctrlKey) form.requestSubmit(); });
  box.replaceChildren(form);
  paint();
  box.showModal();
  name.focus();
}

// --- Đồng bộ ---
let lost = false, warned = false;
async function refresh() {
  try {
    const next = await request("/api/state"), text = JSON.stringify(next);
    lost = false;
    if (text !== seen) {
      const moved = state && page === "profiles" && next.profiles.length !== state.profiles.length;
      // Đang gõ liên kết extension thì chỉ vẽ lại khi danh sách extension đổi.
      const typing = state && page === "extensions" && JSON.stringify(next.extensions) === JSON.stringify(state.extensions) && seen;
      seen = text; state = next;
      typing ? drawSide() : render(moved);
    }
    if (!warned && next.warnings.length) { warned = true; toast(next.warnings.join("\n"), true); }
    if (next.crashed.length) offerCompat();
  } catch (e) {
    if (!lost) toast(e.message, true);
    lost = true;
  }
}

$("add").onclick = () => edit(null);
$("tile").onclick = () => act(() => call("tile"));
$("search").oninput = () => render(true);
$("sort").onchange = () => render(true);
$("search").onkeydown = (e) => { const [first] = visible(); if (e.key === "Enter" && first) open([first.id]); };
addEventListener("keydown", (e) => {
  if (document.querySelector("dialog[open]")) return;
  if (e.ctrlKey && e.key === "f" && page === "profiles") { e.preventDefault(); $("search").focus(); }
  if (e.key === "Escape" && selected.size) { selected.clear(); render(); }
});
addEventListener("dragover", (e) => { e.preventDefault(); document.body.classList.toggle("dropping", page === "extensions"); });
addEventListener("dragleave", (e) => { if (!e.relatedTarget) document.body.classList.remove("dropping"); });
addEventListener("drop", (e) => {
  e.preventDefault(); // không để trình duyệt điều hướng sang file vừa thả
  document.body.classList.remove("dropping");
  if (page === "extensions" && e.dataTransfer.files[0]) uploadExtension(e.dataTransfer.files[0]);
});

await refresh();
setInterval(() => { if (!document.hidden) refresh(); }, 1500);
