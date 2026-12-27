"""Check every function of the interface in Microsoft Edge, with sample data and a simulated Brave.

Needs: pip install playwright pillow

    python tests/check_ui.py [folder for screenshots]
"""
import pathlib
import re
import subprocess
import sys
import tempfile
import threading

from playwright.sync_api import expect, sync_playwright

BASE = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(BASE), str(BASE / "docs")]
from brave_multi import browser  # noqa: E402
from brave_multi.server import make_server  # noqa: E402
from brave_multi.store import AppError  # noqa: E402
from make_images import demo_api, portrait, running  # noqa: E402
from tests.test_extensions import package  # noqa: E402

GROUP = int(sys.argv[2]) if sys.argv[1:2] == ["--group"] else None
FOLDER = sys.argv[1:] if GROUP is None else sys.argv[3:]
SHOTS = pathlib.Path(FOLDER[0]) if FOLDER else None


class Check:
    def __init__(self, page, api):
        self.page, self.api = page, api
        self.bulk = page.locator("#bulk")
        self.editor = page.locator("#editor")

    # --- Helpers ---
    def button(self, name, inside=None):
        return (inside or self.page).get_by_role("button", name=name, exact=True)

    def card(self, name):
        return self.page.locator(".card").filter(has=self.page.get_by_role("heading", name=name))

    def cards(self, count):
        expect(self.page.locator(".card")).to_have_count(count)

    def names(self):
        return [n.removeprefix("★ ") for n in self.page.locator(".card h3").all_inner_texts()]

    def go(self, name):
        self.page.locator("#nav button", has_text=name).click()
        expect(self.page.locator("#title")).to_have_text(name)

    def menu(self, name, item):
        self.button(f"Options for {name}").click()
        self.button(item, self.page.locator(".menu")).click()

    def answer(self, name):
        self.button(name, self.page.locator("#ask")).click()
        expect(self.page.locator("#ask")).to_be_hidden()

    def toast(self, text):
        expect(self.page.locator(".toast", has_text=text).first).to_be_visible()

    def pick(self, *names):
        for name in names:
            self.page.get_by_role("checkbox", name=f"Select {name}").check(force=True)

    def profile(self, name):
        return next(p for p in self.api.store.profiles.values() if p["name"] == name)

    def shot(self, name):
        if SHOTS:
            self.page.wait_for_timeout(300)
            self.page.screenshot(path=SHOTS / f"{name}.png")

    def style(self, selector, prop):
        return self.page.locator(selector).first.evaluate("(e, p) => getComputedStyle(e)[p]", prop)

    # --- Checks ---
    def check_search_sort_groups(self):
        self.cards(8)
        assert self.names()[0] == "Main shop", "pinned first"
        self.page.keyboard.press("Control+f")
        expect(self.page.locator("#search")).to_be_focused()
        for text, count in (("client", 2), ("client sam", 1), ("TUE AND", 1), ("nothing like this", 0)):
            self.page.fill("#search", text)
            self.cards(count)
        expect(self.page.get_by_text("No matching profiles")).to_be_visible()
        self.page.fill("#search", "")
        self.page.select_option("#sort", "last_opened")
        expect(self.page.locator(".card h3").nth(1)).to_have_text("Video channel")
        self.page.select_option("#sort", "name")
        self.page.locator("#groups button", has_text="Clients").click()
        self.cards(2)
        self.go("All profiles")
        self.cards(8)

    def check_open_close_tile(self):
        card = self.card("Testing")
        self.button("Open", card).click()
        expect(card.get_by_text("Running")).to_be_visible()
        self.button("Go to window", card).click()
        self.button("Arrange windows").click()
        self.button("Close", card).click()
        expect(self.button("Open", card)).to_be_visible()
        card.dblclick(position={"x": 100, "y": 30})
        expect(card.get_by_text("Running")).to_be_visible()
        self.button("Close", card).click()
        expect(self.button("Open", card)).to_be_visible()  # closed before it is opened again
        self.page.fill("#search", "testing")
        self.cards(1)
        self.page.press("#search", "Enter")
        expect(card.get_by_text("Running")).to_be_visible()
        self.button("Close", card).click()
        self.page.fill("#search", "")
        self.cards(8)

    def check_create(self):
        self.button("Create profile").click()
        self.shot("create")
        self.button("Create", self.editor).click()
        expect(self.editor.locator(".error")).not_to_be_empty()
        self.editor.get_by_label("Name").fill("New 1\nNew 2")
        self.editor.get_by_label("Group").fill("Fresh")
        self.button("🐼", self.editor).click()
        self.button("Color 5", self.editor).click()
        self.button("Create", self.editor).click()
        self.toast("2 profiles created")
        self.cards(10)
        p = self.profile("New 2")
        assert (p["group"], p["emoji"], p["color"]) == ("Fresh", "🐼", "#2dc4a5"), p
        self.button("Create profile").click()
        self.button("Cancel", self.editor).click()
        expect(self.editor).to_be_hidden()

    def check_edit(self):
        self.menu("New 1", "Edit")
        e = self.editor
        for label, value in (("Name", "Renamed"), ("Label on the card", "VIP"), ("Note", "A note"),
                             ("Start pages", "https://example.com\nhttps://example.org"), ("Proxy", "wrong")):
            e.get_by_label(re.compile("^" + label)).fill(value)
        e.get_by_label("Language").select_option("ja")
        e.get_by_label("Sample notes").uncheck()
        self.button("Save", e).click()
        expect(e.locator(".error")).to_contain_text("proxy")
        e.get_by_label("Proxy").fill("socks5://proxy.example:1080")
        e.locator("input[type=file]").set_input_files(
            {"name": "a.png", "mimeType": "image/png", "buffer": portrait("#ffd7c9", "#b5402c")})
        expect(self.button("Remove picture", e)).to_be_visible()
        self.shot("edit")
        self.button("Save", e).click()
        self.toast("Saved")
        p = self.profile("Renamed")
        assert (p["mark"], p["note"], p["lang"], p["proxy"], len(p["urls"]), len(p["ext_off"])) == \
            ("VIP", "A note", "ja", "socks5://proxy.example:1080", 2, 1), p
        assert self.card("Renamed").locator("img").evaluate("i => i.decode().then(() => i.naturalWidth)") == 256
        self.menu("Renamed", "Edit")
        self.button("Remove picture", e).click()
        e.get_by_label("Name").press("Control+Enter")
        expect(e).to_be_hidden()
        expect(self.card("Renamed").locator("img")).to_have_count(0)

    def check_late_answer(self):
        """An answer that arrives after a newer one must not bring back the old state."""
        late = []

        def hold(route):
            if late:
                return route.continue_()
            late.append((route, route.fetch()))
        self.go("Appearance")
        self.page.route("**/api/state", hold)
        while not late:
            self.page.wait_for_timeout(100)
        self.page.locator("#theme-light").check()
        self.saved("theme", "light")
        self.page.evaluate("""() => { window.back = false; new MutationObserver(() => {
            if (document.documentElement.dataset.theme !== 'light') window.back = true; }).observe(document.documentElement, { attributes: true }); }""")
        late[0][0].fulfill(response=late[0][1])
        self.page.wait_for_timeout(700)
        assert not self.page.evaluate("window.back"), "the old state came back"
        self.page.unroute("**/api/state")

    def check_menu(self):
        self.menu("Renamed", "Pin to top")
        expect(self.card("Renamed").get_by_text("★")).to_be_visible()
        self.menu("Renamed", "Unpin")
        expect(self.card("Renamed").get_by_text("★")).to_have_count(0)
        self.menu("Renamed", "Duplicate settings")
        self.cards(11)
        self.button("Options for Testing").click()
        self.page.keyboard.press("Escape")
        expect(self.page.locator(".menu")).to_have_count(0)

    def check_bulk(self):
        self.pick("New 2", "Testing")
        expect(self.bulk).to_contain_text("2 selected")
        self.shot("bulk")
        self.button("Group", self.bulk).click()
        self.page.locator("#ask input").fill("Together")
        self.answer("Apply")
        expect(self.page.locator("#groups")).to_contain_text("Together")
        self.button("Label", self.bulk).click()
        self.page.locator("#ask input").fill("Both")
        self.answer("Apply")
        expect(self.card("Testing").locator(".mark")).to_have_text("Both")
        self.button("Label", self.bulk).click()
        self.answer("Cancel")
        self.button("Open", self.bulk).click()
        expect(self.card("New 2").get_by_text("Running")).to_be_visible()
        expect(self.card("Testing").get_by_text("Running")).to_be_visible()
        self.button("Close", self.bulk).click()
        expect(self.button("Open", self.card("Testing"))).to_be_visible()
        self.button("Select all", self.bulk).click()
        expect(self.bulk).to_contain_text("11 selected")
        self.button("Open", self.bulk).click()  # many at once: asks first
        expect(self.page.locator("#ask")).to_contain_text("Open 9 profiles?")
        self.answer("Cancel")
        self.button("Clear selection", self.bulk).click()
        expect(self.bulk).not_to_have_class("bulk on")
        self.pick("Testing")
        self.page.keyboard.press("Escape")
        expect(self.bulk).not_to_have_class("bulk on")

    def check_trash(self):
        self.menu("Main shop", "Delete")
        self.answer("Delete")
        self.toast("before deleting it")  # it is running
        self.menu("Renamed (copy)", "Delete")
        self.answer("Cancel")
        self.cards(11)
        self.pick("Renamed (copy)", "New 2")
        self.button("Delete", self.bulk).click()
        self.answer("Delete")
        self.cards(9)
        self.go("Trash")
        rows = self.page.locator(".row")
        expect(rows).to_have_count(4)
        self.shot("trash")
        self.button("Restore", rows.filter(has_text="New 2")).click()
        expect(rows).to_have_count(3)
        self.button("Delete forever", rows.filter(has_text="Renamed")).click()
        self.answer("Delete forever")
        expect(rows).to_have_count(2)
        self.go("All profiles")
        self.cards(10)

    def check_extensions(self):
        self.go("Extensions")
        rows = self.page.locator(".row")
        expect(rows).to_have_count(3)
        link = self.page.get_by_label("Extension link")
        link.fill("not a link")
        self.button("Add").click()
        expect(self.page.locator(".toast.bad").first).to_be_visible()
        expect(link).to_have_value("not a link")
        expect(self.button("Add")).to_be_enabled()
        self.page.locator("#view input[type=file]").set_input_files(
            {"name": "x.zip", "mimeType": "application/zip", "buffer": package({"name": "Uploaded", "version": "1.5"})})
        expect(rows).to_have_count(4)
        self.shot("extensions")
        remove = self.button("Remove", rows.filter(has_text="Uploaded"))
        remove.click()
        self.answer("Remove")
        self.toast("Close all profiles before")
        open_now = set(running)
        running.clear()
        remove.click()
        self.answer("Remove")
        expect(rows).to_have_count(3)
        running.update(open_now)

    def check_performance(self):
        self.go("Performance")
        root = self.page.locator("html")
        for label, motion in (("Light", "off"), ("Full", "full"), ("Balanced", "reduced")):
            self.page.locator(f"#mode-{label.lower()}").check()
            expect(root).to_have_attribute("data-motion", motion)
        for field, value in (("animation", "off"), ("sleep", "on"), ("sleep", "brave"), ("mode", "auto")):
            self.page.locator(f"#{field}-{value}").check()
            self.saved(field, value)
        self.page.locator("#compat").check()
        self.saved("compat", True)
        self.shot("performance")
        self.page.locator("#compat").uncheck()
        self.saved("compat", False)

    def saved(self, field, value):
        for _ in range(50):
            if self.api.performance.settings[field] == value:
                if field in ("theme", "card"):
                    expect(self.page.locator("html")).to_have_attribute("data-" + field, value)
                return
            self.page.wait_for_timeout(50)
        raise AssertionError(f"{field} was not saved as {value}")

    def check_appearance(self):
        self.go("Appearance")
        self.shot("appearance")
        dark = self.style("body", "backgroundColor")
        self.page.locator("#theme-light").check()
        self.saved("theme", "light")
        body = self.page.locator("body")  # colors may fade for a moment, so wait for the final one
        expect(body).to_have_css("background-color", "rgb(243, 244, 246)")
        self.shot("appearance-light")
        self.page.locator("#theme-dark").check()
        self.saved("theme", "dark")
        self.page.emulate_media(color_scheme="light")
        self.page.wait_for_timeout(300)
        expect(body).to_have_css("background-color", dark)  # stays dark although Windows is light
        self.page.emulate_media(color_scheme="dark")
        for color, text in (("#101060", "rgb(255, 255, 255)"), ("#ffe066", "rgb(17, 17, 17)")):
            self.page.locator("#accent").fill(color)
            self.page.locator("#accent").dispatch_event("change")
            self.saved("accent", color)
            expect(self.page.locator("#add")).to_have_css("color", text)
        self.page.locator("#accent-4").click()
        self.saved("accent", "#2dc4a5")
        expect(self.page.locator("#accent-4")).to_have_attribute("aria-pressed", "true")
        widths = []
        for size in ("small", "medium", "large"):
            self.go("Appearance")
            self.page.locator(f"#card-{size}").check()
            self.saved("card", size)
            self.go("All profiles")
            self.cards(8)
            widths.append(self.page.locator(".avatar").first.evaluate("e => e.offsetWidth"))
            self.fits()
            self.shot(f"cards-{size}")
        assert widths == sorted(set(widths)), widths
        self.go("Appearance")
        self.page.locator("#details").uncheck()
        self.saved("details", False)
        self.go("All profiles")
        expect(self.page.locator(".chip").first).to_be_hidden()
        self.shot("cards-no-details")
        self.page.reload()
        self.cards(8)
        expect(self.page.locator("html")).to_have_attribute("data-card", "large")
        self.go("Appearance")
        self.button("Back to the default look").click()
        for field, value in (("theme", "auto"), ("accent", "#ff5b2e"), ("card", "medium"), ("details", True)):
            self.saved(field, value)

    def fits(self):
        """No button text is cut off or sticks out of its card, and nothing scrolls sideways."""
        bad = self.page.evaluate("""() => [...document.querySelectorAll('.card .btn, .top .btn, .choice label, .row .btn')]
            .filter((e) => { const box = e.closest('.card, .top, .choice, .row').getBoundingClientRect(), r = e.getBoundingClientRect();
              return r.width && (e.scrollWidth > e.clientWidth + 1 || r.right > box.right + 1 || r.left < box.left - 1); })
            .map((e) => e.textContent)
            .concat(document.querySelector('#view').scrollWidth > document.querySelector('#view').clientWidth ? ['sideways scroll'] : [])""")
        assert not bad, f"does not fit: {bad}"

    def check_vietnamese_and_small_window(self):
        self.go("Appearance")
        self.page.select_option("#language", "vi")
        expect(self.page.locator("#title")).to_have_text("Giao diện")
        for width in (1240, 700):
            self.page.set_viewport_size({"width": width, "height": 760})
            for i in range(self.page.locator("#nav button").count()):
                self.page.locator("#nav button").nth(i).click()
                self.page.wait_for_timeout(150)
                self.fits()
                self.shot(f"vi-{width}-{i}")
            for size in ("small", "medium", "large"):
                self.page.locator("#nav button").last.click()
                self.page.locator(f"#card-{size}").check()
                self.saved("card", size)
                self.page.locator("#nav button").first.click()
                self.cards(8)
                self.fits()
        self.page.select_option("#language", "en")
        self.page.set_viewport_size({"width": 1240, "height": 760})
        self.go("All profiles")

    def check_close_while_opening(self):
        """On a slow disk, closing a profile that has just opened must not hold up the next one."""
        self.go("All profiles")
        touch, card = self.api.store.touch, self.card("Testing")

        def slow(pid):
            touch(pid)
            self.api.slow.wait(2.5)
        self.api.slow, self.api.store.touch = threading.Event(), slow
        self.button("Open", card).click()
        self.button("Close", card).click()
        self.button("Open", card).click()
        expect(card.get_by_text("Running")).to_be_visible()
        self.api.store.touch = touch
        self.button("Close", card).click()
        expect(self.button("Open", card)).to_be_visible()

    def check_crash_and_errors(self):
        self.go("All profiles")
        pid = self.profile("Testing")["id"]
        self.api.crashed.add(pid)
        expect(self.page.locator("#ask")).to_contain_text("Brave could not run")
        self.answer("Turn on and reopen")
        self.saved("compat", True)
        expect(self.card("Testing").get_by_text("Running")).to_be_visible()
        self.api.crashed.add(pid)
        self.toast("even in compatibility mode")

        def fail(*_):
            raise AppError("Sample error")
        self.api.brave.open = fail
        self.button("Open", self.card("Personal")).click()
        self.toast("Sample error")
        expect(self.button("Open", self.card("Personal"))).to_be_enabled()
        self.api.do_memory = lambda count: {"free_gb": 0.5, "low": True}
        self.button("Open", self.card("Personal")).click()
        expect(self.page.locator("#ask")).to_contain_text("almost out of memory")
        self.answer("Cancel")


# The checks of one group follow each other on the same data. Groups are independent and run at the same time.
GROUPS = (
    ("search_sort_groups", "open_close_tile", "create", "edit", "menu", "bulk", "trash"),
    ("extensions", "performance", "late_answer", "close_while_opening", "crash_and_errors"),
    ("appearance",),
    ("vietnamese_and_small_window",),
)


def run(group):
    errors = []
    with tempfile.TemporaryDirectory() as root, sync_playwright() as p:
        api = demo_api(root)
        browser.tile = len
        server = make_server(api)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        edge = p.chromium.launch(channel="msedge")
        page = edge.new_context(viewport={"width": 1240, "height": 760}, color_scheme="dark").new_page()
        page.set_default_timeout(6000)
        expect.set_options(timeout=8000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"http://127.0.0.1:{server.server_port}/?k={server.token}")
        expect(page.locator(".card")).to_have_count(8)
        check = Check(page, api)
        for name in group:
            getattr(check, "check_" + name)()
            assert not errors, f"errors in the page: {errors}"
            print("Passed:", name.replace("_", " "), flush=True)
        edge.close()
        server.shutdown()


def main():
    assert {n for g in GROUPS for n in g} == {n[6:] for n in vars(Check) if n.startswith("check_")}
    jobs = [subprocess.Popen([sys.executable, __file__, "--group", str(i), *sys.argv[1:]]) for i in range(len(GROUPS))]
    sys.exit(any([job.wait() for job in jobs]))


if __name__ == "__main__":
    if SHOTS:
        SHOTS.mkdir(parents=True, exist_ok=True)
    if GROUP is None:
        main()
    run(GROUPS[GROUP])
