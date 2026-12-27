const TOKEN = new URLSearchParams(location.search).get("k") ?? "";
const COLORS = ["#ff6b57", "#ffb02e", "#ffe066", "#7bd88f", "#2dc4a5", "#5cc8ff", "#7c8cff", "#c792ea", "#ff8fb8", "#b8c0cc"];
const EMOJIS = [..."🦊🐼🐸🐙🦁🐳🦉🐝🌵🍀🍉🍩🚀🎧🎮🎬📚💼🛒💬🏦⚽🎨🧪"];
const LANGS = [["", "Same as this PC"], ["vi", "Tiếng Việt"], ["en-US", "English (US)"], ["en-GB", "English (UK)"],
  ["ja", "日本語"], ["ko", "한국어"], ["zh-CN", "中文 (简体)"], ["zh-TW", "中文 (繁體)"], ["th", "ไทย"], ["id", "Bahasa Indonesia"],
  ["fr", "Français"], ["de", "Deutsch"], ["es", "Español"], ["pt-BR", "Português (Brasil)"], ["ru", "Русский"]];
const PAGES = { profiles: "All profiles", extensions: "Extensions", trash: "Trash", performance: "Performance", appearance: "Appearance" };
const THEMES = { auto: "Same as Windows", light: "Light theme", dark: "Dark theme" };
const SIZES = { small: "Small", medium: "Medium", large: "Large" };
const ACCENTS = ["#ff5b2e", ...COLORS.slice(1)];
const MODES = { light: "Light", balanced: "Balanced", full: "Full" };
const MOTIONS = { full: "Full", reduced: "Fast", off: "Off" };

const $ = (id) => document.getElementById(id);
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const selected = new Set(), busy = new Set(), closed = new Set(), cards = new Map(), queue = [];
let state = null, seen = "", page = "profiles", group = null, opening = false, offering = false;
let language = "en", texts = {}, byName = collate("en");

// --- Language ---
/** Texts are written in English; <language>.json holds the translations. */
function t(text, values = {}) {
  return (texts[text] ?? text).replace(/\{(\w+)\}/g, (all, key) => values[key] ?? all);
}
function collate(code) { return new Intl.Collator(code, { numeric: true, sensitivity: "base" }).compare; }

async function useLanguage(code) {
  texts = code === "en" ? {} : await (await fetch(`/${code}.json`)).json();
  language = code;
  byName = collate(code);
  document.documentElement.lang = $("language").value = code;
  for (const el of document.querySelectorAll("[data-t]")) el.textContent = t(el.dataset.t);
  for (const el of document.querySelectorAll("[data-label]")) el.setAttribute("aria-label", t(el.dataset.label));
  for (const el of document.querySelectorAll("[data-hint]")) el.placeholder = t(el.dataset.hint);
  cards.clear();
  $("view").replaceChildren();
}

// --- Helpers ---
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
  // A modal dialog covers everything else, so messages have to be in the top layer.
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
    throw new Error(t("Lost the connection to the app. Close this window and open it again."));
  }
  const data = await response.json();
  if (!response.ok) throw new Error(data.error);
  return data;
}
const call = async (name, args = {}) => (await request("/api/" + name, { method: "POST", body: JSON.stringify(args) })).result;

/** Run an action, report any error, then refresh. Returns true on success. */
async function act(fn, done) {
  let ok = true;
  try { await fn(); if (done) toast(done); } catch (e) { ok = false; toast(e.message, true); }
  await refresh();
  return ok;
}

function ago(seconds) {
  if (!seconds) return t("Never opened");
  const minutes = Math.floor(Math.max(0, Date.now() / 1000 - seconds) / 60);
  if (minutes < 1) return t("Just opened");
  if (minutes < 60) return t("{n} min ago", { n: minutes });
  if (minutes < 1440) return t("{n} h ago", { n: Math.floor(minutes / 60) });
  if (minutes < 43200) return t("{n} d ago", { n: Math.floor(minutes / 1440) });
  return new Date(seconds * 1000).toLocaleDateString(language, { dateStyle: "medium" });
}

const face = (p) => p.avatar
  ? h("img", { src: `/avatar/${p.id}?k=${TOKEN}&v=${p.avatar}`, alt: "" })
  : p.emoji || [...(p.name || "?")][0].toLocaleUpperCase(language);

const find = (id) => state.profiles.find((p) => p.id === id);
const groupsOf = () => [...new Set(state.profiles.map((p) => p.group).filter(Boolean))].sort(byName);

function visible() {
  const words = $("search").value.toLowerCase().split(/\s+/).filter(Boolean), key = $("sort").value;
  return state.profiles
    .filter((p) => (group === null || p.group === group)
      && words.every((w) => `${p.name} ${p.group} ${p.mark} ${p.note}`.toLowerCase().includes(w)))
    .sort((a, b) => b.pinned - a.pinned || (key === "name" ? 0 : b[key] - a[key]) || byName(a.name, b.name));
}

// --- Questions ---
function ask({ title, text, ok, danger, input }) {
  const box = $("ask");
  return new Promise((resolve) => {
    const field = input && h("input", { "aria-label": title, value: input.value ?? "", placeholder: input.placeholder, list: input.list });
    box.replaceChildren(h("form", { method: "dialog", onsubmit: () => { box.returnValue = "ok"; } },
      h("h2", {}, title), text && h("p", {}, text), field,
      h("div", { class: "foot" },
        h("button", { type: "button", class: "btn", onclick: () => box.close("") }, t("Cancel")),
        h("button", { class: danger ? "btn danger" : "btn primary", value: "ok" }, ok))));
    box.returnValue = "";
    box.onclose = () => resolve(box.returnValue === "ok" ? (field ? field.value : true) : null);
    box.showModal();
    field?.select();
  });
}

// --- Profile actions ---
async function open(ids) {
  const fresh = ids.filter((id) => !find(id).running && !busy.has(id));
  const running = ids.filter((id) => find(id).running);
  if (running.length) act(async () => { for (const id of running) await call("open", { id }); });
  if (!fresh.length) return;
  try {
    const { low, free_gb } = await call("memory", { count: fresh.length + queue.length });
    if ((low || fresh.length >= state.performance.plan.confirm_at) && !await ask({
      title: fresh.length > 1 ? t("Open {n} profiles?", { n: fresh.length }) : t("This PC is almost out of memory"),
      text: low ? t("Only {free} GB of RAM is free. Opening more may slow down this PC. Close some profiles first if you can.", { free: free_gb.toLocaleString(language) })
        : t("Each profile is a separate Brave, so this uses quite a lot of memory."),
      ok: t("Open"),
    })) return;
  } catch (e) { return toast(e.message, true); }
  fresh.forEach((id) => busy.add(id));
  queue.push(...fresh);
  render();
  openQueue();
}

/** Open one after another. On a slow PC or a hard disk, wait for the previous profile and pause a little. */
async function openQueue() {
  if (opening) return;
  opening = true;
  while (queue.length) {
    const id = queue.shift(), gap = state.performance.plan.gap_ms;
    if (!find(id)) continue;
    closed.delete(id);
    try { await call("open", { id }); } catch (e) { toast(e.message, true); busy.delete(id); render(); continue; }
    // Stop showing it as opening once Brave appears, or after 12 seconds if it cannot start.
    setTimeout(() => { busy.delete(id); render(); }, 12000);
    if (!gap || !queue.length) continue;
    for (let i = 0; i < 25 && !find(id)?.running && !closed.has(id) && !state.crashed.includes(id); i++) { await wait(400); await refresh(); }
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
  ids.forEach((id) => closed.add(id)); // the queue must not wait for these to appear
  dequeue(ids);
  render();
  return act(async () => { for (const id of ids) await call("close", { id }); });
}

/** Brave crashed right after opening: offer compatibility mode. */
async function offerCompat() {
  if (offering || document.querySelector("dialog[open]")) return;
  offering = true;
  const ids = state.crashed.filter((id) => find(id)), names = ids.map((id) => find(id).name).join(", ");
  ids.forEach((id) => busy.delete(id));
  render();
  try {
    await call("dismiss");
    if (state.performance.settings.compat) toast(t("{names} closed right after opening, even in compatibility mode. Run update.cmd to update Brave.", { names }), true);
    else if (await ask({
      title: t("Brave could not run"),
      text: t("{names} closed right after opening. This is usually caused by the graphics card. Turn on compatibility mode and open again?", { names }),
      ok: t("Turn on and reopen"),
    })) {
      await call("performance", { changes: { compat: true } });
      await refresh();
      await open(ids.filter((id) => find(id)));
    }
  } catch (e) { toast(e.message, true); }
  offering = false;
}

async function trash(ids) {
  const all = ids.map((id) => find(id).name), first = all.slice(0, 6).join(", ");
  const names = all.length > 6 ? t("{names} and {n} more", { names: first, n: all.length - 6 }) : first;
  const text = t("{names}. You can restore from the Trash.", { names });
  if (!await ask({ title: ids.length > 1 ? t("Delete {n} profiles?", { n: ids.length }) : t("Delete this profile?"), text, ok: t("Delete"), danger: true })) return;
  dequeue(ids);
  if (await act(async () => { for (const id of ids) await call("trash", { id }); }, t("Moved to the Trash"))) selected.clear();
  render();
}

function openMenu(p, button) {
  const item = (text, fn) => h("button", { onclick: () => { menu.hidePopover(); fn(); } }, text);
  const menu = h("div", { class: "menu", popover: "auto" },
    item(t("Edit"), () => edit(p)),
    item(p.pinned ? t("Unpin") : t("Pin to top"), () => act(() => call("update", { ids: [p.id], changes: { pinned: !p.pinned } }))),
    item(t("Duplicate settings"), () => act(() => call("duplicate", { id: p.id }), t("Duplicated, without accounts"))),
    item(t("Delete"), () => trash([p.id])));
  menu.addEventListener("toggle", (e) => { if (e.newState === "closed") menu.remove(); });
  document.body.append(menu);
  menu.showPopover();
  const at = button.getBoundingClientRect();
  menu.style.left = `${Math.max(8, at.right - menu.offsetWidth)}px`;
  menu.style.top = `${Math.min(at.bottom + 4, innerHeight - menu.offsetHeight - 8)}px`;
  menu.firstChild.focus();
}

// --- Drawing ---
function card(p) {
  const waiting = busy.has(p.id) && !p.running;
  const toggle = (e) => { e.target.checked ? selected.add(p.id) : selected.delete(p.id); render(); };
  const chips = [p.proxy && t("Proxy"), p.lang && (LANGS.find(([code]) => code === p.lang)?.[1] ?? p.lang), p.note].filter(Boolean);
  return h("article", {
    class: ["card", p.running && "running", waiting && "busy", selected.has(p.id) && "selected"].filter(Boolean).join(" "),
    vars: { "--c": p.color, "view-transition-name": "p" + p.id },
    ondblclick: (e) => { if (!e.target.closest("button, input")) open([p.id]); },
  },
  h("input", { type: "checkbox", class: "pick", checked: selected.has(p.id), "aria-label": t("Select {name}", { name: p.name }), onchange: toggle }),
  h("button", { class: "dots", "aria-label": t("Options for {name}", { name: p.name }), onclick: (e) => openMenu(p, e.currentTarget) }, "⋯"),
  h("div", { class: "avatar" }, face(p), p.mark && h("span", { class: "mark", title: p.mark }, p.mark)),
  h("h3", { title: p.name }, p.pinned ? "★ " : "", p.name),
  h("p", { class: p.running ? "meta live" : "meta" }, p.running ? t("Running") : [p.group, ago(p.last_opened)].filter(Boolean).join(" · ")),
  h("div", { class: "chips" }, chips.map((c) => h("span", { class: "chip", title: c === t("Proxy") ? p.proxy : c }, c))),
  h("div", { class: "actions" }, p.running
    ? [h("button", { class: "btn", onclick: () => act(() => call("open", { id: p.id })) }, t("Go to window")),
      h("button", { class: "btn", onclick: () => close([p.id]) }, t("Close"))]
    : h("button", { class: "btn primary", disabled: waiting, onclick: () => open([p.id]) }, waiting ? t("Opening…") : t("Open"))));
}

function empty(title, text, button) {
  return h("div", { class: "empty" }, h("img", { class: "orbit", src: "/icon.svg", alt: "" }), h("b", {}, title), h("p", {}, text), button);
}

function drawProfiles(view) {
  const list = visible();
  if (!list.length) {
    cards.clear();
    view.replaceChildren(state.profiles.length
      ? empty(t("No matching profiles"), t("Try another search or another group."))
      : empty(t("Create your first profile"), t("Each profile is a separate Brave with its own accounts, cookies and extension data."),
        h("button", { class: "btn primary", onclick: () => edit(null) }, t("Create profile"))));
    return;
  }
  let grid = view.querySelector(".grid");
  if (!grid) { cards.clear(); grid = h("div", { class: "grid" }); view.replaceChildren(grid); }
  grid.classList.toggle("picking", selected.size > 0);
  // Only rebuild cards that really changed, so animations and focus are not interrupted.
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
  toast(t("Installing the extension…"));
  await act(() => request("/api/ext_upload", { method: "POST", body: file }), t("Added. Takes effect when a profile is reopened."));
}

function drawExtensions(view) {
  const link = h("input", { placeholder: t("Paste a Chrome Web Store link"), "aria-label": t("Extension link"), required: true });
  const add = h("button", { class: "btn primary" }, t("Add"));
  const file = h("input", { type: "file", accept: ".crx,.zip", hidden: true, onchange: () => file.files[0] && uploadExtension(file.files[0]) });
  const submit = async (e) => {
    e.preventDefault();
    add.disabled = true; add.textContent = t("Downloading…");
    if (await act(() => call("ext_add", { link: link.value }), t("Added. Takes effect when a profile is reopened."))) { seen = ""; await refresh(); }
    else { add.disabled = false; add.textContent = t("Add"); } // keep the link, so it can be corrected
  };
  view.replaceChildren(
    h("p", { class: "lead" }, t("Add once and every profile gets it. Extension data stays separate in each profile. To turn one off for a profile, edit that profile.")),
    h("form", { class: "adder", onsubmit: submit }, link, add, h("button", { type: "button", class: "btn", onclick: () => file.click() }, t("Choose file")), file),
    state.extensions.length ? h("div", { class: "rows" }, state.extensions.map((e) => h("div", { class: "row" },
      h("div", { class: "tile" }, e.icon ? h("img", { src: `/exticon/${e.id}?k=${TOKEN}&v=${e.version}`, alt: "" }) : e.name[0]),
      h("div", {}, h("b", {}, e.name), h("small", {}, t("Version {version}", { version: e.version }))),
      e.source === "store" && h("button", { class: "btn", onclick: (ev) => { ev.target.disabled = true; act(() => call("ext_add", { link: e.id }), t("Updated")).then(() => { ev.target.disabled = false; }); } }, t("Update")),
      h("button", { class: "btn danger", onclick: async () => {
        if (await ask({ title: t("Remove {name}?", { name: e.name }), text: t("The extension will disappear from every profile."), ok: t("Remove"), danger: true })) act(() => call("ext_remove", { id: e.id }), t("Removed"));
      } }, t("Remove"))))) : empty(t("No shared extensions yet"), t("Paste a link from the Chrome Web Store, or drop a .crx or .zip file here.")));
}

function drawTrash(view) {
  view.replaceChildren(state.trash.length ? h("div", { class: "rows" }, state.trash.map((p) => h("div", { class: "row" },
    h("div", { class: "tile", vars: { "--c": p.color } }, face({ ...p, avatar: 0 })),
    h("div", {}, h("b", {}, p.name)),
    h("button", { class: "btn", onclick: () => act(() => call("restore", { id: p.id }), t("Restored")) }, t("Restore")),
    h("button", { class: "btn danger", onclick: async () => {
      if (await ask({ title: t("Delete {name} forever?", { name: p.name }), text: t("The cookies, passwords and history of this profile will be lost and cannot be recovered."), ok: t("Delete forever"), danger: true })) act(() => call("purge", { id: p.id }), t("Deleted forever"));
    } }, t("Delete forever"))))) : empty(t("The Trash is empty"), t("Deleted profiles stay here so you can restore them.")));
}

// --- Settings pages ---
const save = (changes) => act(() => call("performance", { changes }));

function choice(field, title, options, hint) {
  return h("fieldset", { class: options.some(([, , about]) => about) ? "choice" : "choice short" },
    h("legend", {}, title),
    options.map(([value, text, about]) => h("label", {},
      h("input", { type: "radio", name: field, id: `${field}-${value}`, checked: state.performance.settings[field] === value, onchange: () => save({ [field]: value }) }),
      h("span", {}, h("b", {}, text), about && h("small", {}, about)))),
    hint && h("p", { class: "hint" }, hint));
}
function checkbox(field, title, about) {
  return h("label", {}, h("input", { type: "checkbox", id: field, checked: state.performance.settings[field], onchange: (e) => save({ [field]: e.target.checked }) }),
    h("span", {}, h("b", {}, title), h("small", {}, about)));
}
function showSettings(view, ...children) {
  const focused = document.activeElement?.id;
  view.replaceChildren(h("div", { class: "settings" }, ...children));
  if (focused && view.querySelector("#" + CSS.escape(focused))) $(focused).focus();
}

function drawAppearance(view) {
  const { accent } = state.performance.settings;
  showSettings(view,
    h("p", { class: "lead" }, t("Changes apply right away and only to this window, not to your profiles. To make all text larger or smaller, press Ctrl and + or −.")),
    choice("theme", t("Theme"), Object.entries(THEMES).map(([value, text]) => [value, t(text)])),
    h("fieldset", { class: "choice" }, h("legend", {}, t("Main color")),
      h("div", { class: "swatches" },
        ACCENTS.map((c, i) => h("button", { type: "button", id: `accent-${i}`, "aria-label": t("Color {n}", { n: i + 1 }), "aria-pressed": String(c === accent), vars: { background: c }, onclick: () => save({ accent: c }) })),
        h("input", { type: "color", id: "accent", value: accent, "aria-label": t("Other color"), oninput: (e) => useAccent(e.target.value), onchange: (e) => save({ accent: e.target.value }) }))),
    choice("card", t("Card size"), Object.entries(SIZES).map(([value, text]) => [value, t(text)])),
    h("fieldset", { class: "choice" }, h("legend", {}, t("On the cards")),
      checkbox("details", t("Show note, proxy and language"), t("Turn off for shorter cards, or to keep notes private when others can see the screen."))),
    h("div", {}, h("button", { class: "btn", id: "reset-look", onclick: () => save({ theme: "auto", accent: ACCENTS[0], card: "medium", details: true }) }, t("Back to the default look"))));
}

/** The main color, with black or white text on it, whichever is easier to read. */
function useAccent(color) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16) / 255).map((v) => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4);
  const { style } = document.documentElement;
  style.setProperty("--accent", color);
  style.setProperty("--on-accent", .2126 * r + .7152 * g + .0722 * b > .179 ? "#111" : "#fff");
}

function drawPerformance(view) {
  const { plan, machine } = state.performance;
  const sleeping = { 1: t("on, medium"), 2: t("on, maximum") }[plan.sleep] ?? t("left to Brave");
  showSettings(view,
    h("p", { class: "lead" }, [
      t("This PC has {ram} GB of RAM and {threads} CPU threads.", { ram: machine.ram_gb, threads: machine.threads }),
      machine.hdd && t("The data is on a hard disk (HDD)."),
      t("The current mode is {mode}. Changes apply the next time a profile is opened.", { mode: t(MODES[plan.mode]) }),
    ].filter(Boolean).join(" ")),
    choice("mode", t("Mode"), [
      ["auto", t("Automatic for this PC"), t("Worked out again when moved to another PC.")],
      ["light", t(MODES.light), t("For slower PCs with 8 GB of RAM or less.")],
      ["balanced", t(MODES.balanced), t("For mid-range PCs with about 16 GB of RAM.")],
      ["full", t(MODES.full), t("For fast PCs. Keeps Brave's own settings.")]]),
    choice("animation", t("Animations"), [
      ["auto", t("Same as mode"), t("Now: {value}.", { value: t(MOTIONS[plan.animation]) })],
      ...Object.entries(MOTIONS).map(([value, text]) => [value, t(text)])],
      t("Applies to this window and to Brave. When off, websites are told that you prefer reduced motion.")),
    choice("sleep", t("Put unused tabs to sleep"), [
      ["auto", t("Same as mode"), t("Now: {value}.", { value: sleeping })],
      ["on", t("On"), t("Frees RAM. A tab reloads when you return to it.")],
      ["brave", t("Let Brave decide"), t("Uses the setting in Brave.")]]),
    h("fieldset", { class: "choice" }, h("legend", {}, t("If Brave has display problems")),
      checkbox("compat", t("Compatibility mode"), t("Does not use the graphics card. Only turn on if Brave shows a black screen or closes by itself."))));
}

function drawSide() {
  const go = (to, name = null) => () => { page = to; group = name; selected.clear(); render(true); $("view").scrollTop = 0; };
  const link = (text, count, current, fn) => h("button", { "aria-current": String(current), onclick: fn }, h("span", {}, text), h("span", { class: "count" }, String(count)));
  const counts = { profiles: state.profiles.length, extensions: state.extensions.length, trash: state.trash.length, performance: t(MODES[state.performance.plan.mode]), appearance: "" };
  $("nav").replaceChildren(...Object.entries(PAGES).map(([id, text]) => link(t(text), counts[id], page === id && group === null, go(id))));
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
    const value = await ask({ title, text: t("Leave empty to clear."), ok: t("Apply"), input: { placeholder } });
    if (value !== null) act(() => call("update", { ids, changes: { [field]: value } }), t("Updated"));
  };
  bar.replaceChildren(h("b", {}, t("{n} selected", { n: ids.length })),
    h("button", { class: "btn primary", onclick: () => open(ids.filter((id) => !find(id).running)) }, t("Open")),
    h("button", { class: "btn", onclick: () => close(ids) }, t("Close")),
    h("button", { class: "btn", onclick: () => set("group", t("Change group"), t("Group name")) }, t("Group")),
    h("button", { class: "btn", onclick: () => set("mark", t("Change label"), t("For example: Main")) }, t("Label")),
    h("button", { class: "btn danger", onclick: () => trash(ids) }, t("Delete")),
    h("button", { class: "btn", onclick: () => { visible().forEach((p) => selected.add(p.id)); render(); } }, t("Select all")),
    h("button", { class: "btn", onclick: () => { selected.clear(); render(); } }, t("Clear selection")));
}

function draw() {
  if (group !== null && !groupsOf().includes(group)) group = null;
  for (const id of [...selected]) if (!find(id)) selected.delete(id);
  for (const id of [...busy]) if (find(id)?.running) busy.delete(id);
  drawSide();
  $("title").textContent = group ?? t(PAGES[page]);
  for (const id of ["search", "sort", "tile", "add"]) $(id).hidden = page !== "profiles";
  $("tile").hidden ||= state.profiles.filter((p) => p.running).length < 2;
  ({ profiles: drawProfiles, extensions: drawExtensions, trash: drawTrash, performance: drawPerformance, appearance: drawAppearance })[page]($("view"));
  drawBulk();
}
function render(animate = false) {
  if (!state) return;
  const { settings, plan } = state.performance;
  Object.assign(document.documentElement.dataset, { motion: plan.animation, theme: settings.theme, card: settings.card, details: settings.details ? "on" : "off" });
  useAccent(settings.accent);
  if (animate && state.performance.plan.animation !== "off" && document.startViewTransition && !document.hidden) document.startViewTransition(draw).ready.catch(() => {}); // skipped when a newer one starts
  else draw();
}

// --- Create and edit ---
async function shrink(file) {
  const bitmap = await createImageBitmap(file).catch(() => { throw new Error(t("Could not read this picture.")); });
  const side = Math.min(bitmap.width, bitmap.height), size = Math.min(256, side), canvas = h("canvas", { width: size, height: size });
  canvas.getContext("2d").drawImage(bitmap, (bitmap.width - side) / 2, (bitmap.height - side) / 2, side, side, 0, 0, size, size);
  return canvas.toDataURL("image/png");
}

function edit(p) {
  const box = $("editor"), form = h("form", { novalidate: true });
  const value = p ?? { name: "", group: group ?? "", mark: "", note: "", color: COLORS[state.profiles.length % COLORS.length], emoji: "", urls: [], proxy: "", lang: "", ext_off: [], avatar: 0 };
  let color = value.color, emoji = value.emoji, image; // image: undefined = keep, null = remove
  const input = (props) => h("input", { autocomplete: "off", spellcheck: "false", ...props });
  const label = (text, field, hint) => h("label", {}, h("span", {}, text), field, hint && h("small", { class: "hint" }, hint));

  const name = p ? input({ value: p.name, maxlength: "80" }) : h("textarea", { rows: "2", spellcheck: "false", placeholder: t("For example: Shop 1") });
  const groupField = input({ value: value.group, list: "group-list" }), mark = input({ value: value.mark, placeholder: t("For example: Main") });
  const note = h("textarea", { rows: "2" }, value.note), urls = h("textarea", { rows: "2", spellcheck: "false", placeholder: "https://…" }, value.urls.join("\n"));
  const proxy = input({ value: value.proxy, placeholder: t("socks5://server:port") });
  const lang = h("select", {}, LANGS.map(([code, text]) => h("option", { value: code, selected: code === value.lang }, code ? text : t(text))));
  const extensions = state.extensions.map((e) => [e.id, h("input", { type: "checkbox", checked: !value.ext_off.includes(e.id) }), e.name]);
  const error = h("span", { class: "error", role: "alert" });
  const save = h("button", { class: "btn primary" }, p ? t("Save") : t("Create"));

  const preview = h("div", { class: "avatar" }), swatches = h("div", { class: "swatches" }), emojis = h("div", { class: "emojis" });
  const picker = h("input", { type: "color", value: color, "aria-label": t("Other color"), oninput: (e) => { color = e.target.value; paint(); } });
  const removeImage = h("button", { type: "button", class: "btn", onclick: () => { image = null; paint(); } }, t("Remove picture"));
  const setImage = async (f) => { try { if (f) { image = await shrink(f); paint(); } } catch (e) { toast(e.message, true); } };
  const file = h("input", { type: "file", accept: "image/*", hidden: true, onchange: () => setImage(file.files[0]) });
  swatches.append(...COLORS.map((c, i) => h("button", { type: "button", "data-v": c, "aria-label": t("Color {n}", { n: i + 1 }), vars: { background: c }, onclick: () => { color = c; picker.value = c; paint(); } })), picker);
  emojis.append(...["", ...EMOJIS].map((e) => h("button", { type: "button", "data-v": e, "aria-label": e || t("Use the first letter"), onclick: () => { emoji = e; if (p?.avatar || image) image = null; paint(); } }, e || "Aa")));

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
    h("h2", {}, p ? t("Edit profile") : t("Create profile")),
    h("div", { class: "look" }, preview, h("div", {}, h("button", { type: "button", class: "btn", onclick: () => file.click() }, t("Choose picture")), removeImage, file)),
    h("div", { class: "field" }, h("span", {}, t("Icon")), emojis),
    h("div", { class: "field" }, h("span", {}, t("Color")), swatches),
    label(t("Name"), name, !p && t("Each line creates a profile.")),
    h("div", { class: "two" }, label(t("Group"), groupField), label(t("Label on the card"), mark)),
    h("datalist", { id: "group-list" }, groupsOf().map((g) => h("option", { value: g }))),
    label(t("Note"), note, t("Do not write passwords here; notes are not encrypted.")),
    label(t("Start pages"), urls, t("One address per line.")),
    h("div", { class: "two" }, label(t("Proxy"), proxy), label(t("Language"), lang)),
    extensions.length > 0 && h("div", { class: "field" }, h("span", {}, t("Shared extensions")), extensions.map(([, box, text]) => h("label", { class: "check" }, box, h("span", {}, text)))),
    p?.running && h("p", { class: "hint" }, t("This profile is running. The proxy, language and extensions change the next time it is opened."))),
  h("div", { class: "foot" }, error, h("button", { type: "button", class: "btn", onclick: () => box.close() }, t("Cancel")), save));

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
      toast(p ? t("Saved") : ids.length > 1 ? t("{n} profiles created", { n: ids.length }) : t("Profile created"));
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

// --- Sync ---
let lost = false, warned = false, asked = 0, shown = 0;
async function refresh() {
  const turn = ++asked;
  try {
    const next = await request("/api/state"), text = JSON.stringify(next);
    lost = false;
    if (turn < shown) return; // a newer answer came first; this one would bring back the old state
    shown = turn;
    if (text !== seen) {
      const moved = state && page === "profiles" && next.profiles.length !== state.profiles.length;
      // While an extension link is being typed, only redraw when the extension list changes.
      const typing = state && page === "extensions" && JSON.stringify(next.extensions) === JSON.stringify(state.extensions) && seen && next.performance.settings.language === language;
      if (next.performance.settings.language !== language) await useLanguage(next.performance.settings.language);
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
$("language").onchange = async (e) => {
  if (!await act(() => call("performance", { changes: { language: e.target.value } }))) e.target.value = language;
};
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
  e.preventDefault(); // keep the browser from opening the dropped file
  document.body.classList.remove("dropping");
  if (page === "extensions" && e.dataTransfer.files[0]) uploadExtension(e.dataTransfer.files[0]);
});

await refresh();
setInterval(() => { if (!document.hidden) refresh(); }, 1500);
