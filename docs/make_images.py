"""Redraw the pictures in docs/images from sample data, and exe/icon.ico from ui/icon.svg. No real profile is opened or read.

Needs: pip install playwright pillow. Uses the Microsoft Edge that comes with Windows.

    python docs/make_images.py
"""
import io
import pathlib
import sys
import tempfile
import threading
import time

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

OUT = pathlib.Path(__file__).resolve().parent / "images"
ICON = OUT.parent.parent / "exe" / "icon.ico"
sys.path.insert(0, str(OUT.parent.parent))
from brave_multi import browser  # noqa: E402
from brave_multi.browser import Brave  # noqa: E402
from brave_multi.extensions import Extensions  # noqa: E402
from brave_multi.performance import Machine  # noqa: E402
from brave_multi.server import Api, make_server  # noqa: E402
from brave_multi.store import Store  # noqa: E402
from tests.test_extensions import package  # noqa: E402

SAMPLE = (  # name, group, label, color, icon, note, opened (hours ago)
    ("Main shop", "Sales", "Main", "#ff6b57", "", "Orders and ads", 1),
    ("Second shop", "Sales", "", "#ffb02e", "🛒", "", 0),
    ("Video channel", "Content", "Filming", "#2dc4a5", "🎬", "Posts on Tue and Fri", 3),
    ("Company socials", "Content", "", "#5cc8ff", "", "", 0),
    ("Personal", "", "", "#ff8fb8", "🦊", "", 40),
    ("Client Alex", "Clients", "Review", "#c792ea", "", "", 0),
    ("Client Sam", "Clients", "", "#7bd88f", "🐼", "", 300),
    ("Testing", "", "", "#b8c0cc", "🧪", "", 0),
)
WIDTH, HEIGHT = 1240, 760
running = set()


class DemoBrave(Brave):
    """Opening a profile only marks it as running."""
    version = "159.1.101.68"

    def open(self, profile, user_data_dir, *_):
        if user_data_dir not in running:  # already open: the real one only shows its window
            time.sleep(.2)
            running.add(user_data_dir)


class DemoApi(Api):
    def do_memory(self, count):
        return {"free_gb": 9.5, "low": False}


def portrait(back, front):
    image = Image.new("RGB", (256, 256), back)
    draw = ImageDraw.Draw(image)
    draw.ellipse((60, 110, 196, 290), front)
    draw.ellipse((85, 45, 171, 131), front)
    data = io.BytesIO()
    image.save(data, "PNG")
    return data.getvalue()


def demo_api(root):
    browser.find_pid = lambda folder: 1 if folder in running else None
    browser.focus = lambda folder: True
    browser.close = running.discard
    store, extensions = Store(root), Extensions(root)
    ids = []
    for name, group, mark, color, emoji, note, hours in SAMPLE:
        pid, = store.create([name], {"group": group, "mark": mark, "color": color, "emoji": emoji, "note": note})
        if hours:
            store._save({**store.get(pid), "last_opened": time.time() - hours * 3600})
        ids.append(pid)
    store.set_avatar(ids[0], portrait("#ffd7c9", "#b5402c"))
    store.set_avatar(ids[5], portrait("#e9d5ff", "#5b3a86"))
    store.update([ids[0]], {"pinned": True})
    store.update([ids[3]], {"proxy": "socks5://proxy.example:1080", "lang": "en-US"})
    running.update({store.browser_dir(ids[0]), store.browser_dir(ids[2])})
    for name, group in (("Old shop", "Sales"), ("Summer campaign", "Content")):
        pid, = store.create([name], {"group": group, "emoji": "📚"})
        store.trash(pid)
    for name, version in (("Sample notes", "1.0"), ("Sample password manager", "4.2"), ("Sample translator", "2.1")):
        extensions.add(package({"name": name, "version": version}), True)
    api = DemoApi(store, DemoBrave("app"), extensions)
    api.performance.machine = Machine(15.9, 12)
    api.do_performance({})
    return api


def open_page(chrome, url, **options):
    context = chrome.new_context(viewport={"width": WIDTH, "height": HEIGHT}, reduced_motion="reduce",
                                 **{"color_scheme": "dark", "device_scale_factor": 1.5, **options})
    page = context.new_page()
    page.on("pageerror", lambda e: sys.exit(f"Error in the page: {e}"))
    page.goto(url)
    page.wait_for_selector(".card")
    return page


def stills(page):
    def shot(name):
        page.wait_for_timeout(250)
        page.screenshot(path=OUT / name)

    def menu(name):
        page.locator("#nav button", has_text=name).click()

    shot("main.png")
    page.get_by_role("button", name="Options for Company socials").click()
    page.get_by_role("button", name="Edit", exact=True).click()
    shot("edit.png")
    page.get_by_role("button", name="Cancel").click()
    menu("Extensions")
    shot("extensions.png")
    menu("Performance")
    shot("performance.png")
    menu("Appearance")
    shot("appearance.png")
    menu("All profiles")
    page.select_option("#language", "vi")
    page.get_by_role("heading", name="Tất cả profile").wait_for()
    shot("main-vi.png")
    page.select_option("#language", "en")
    page.get_by_role("heading", name="All profiles").wait_for()


def animation(page):
    """Search, open one profile, then select the two clients and open them together."""
    frames = []

    def frame(ms):
        page.wait_for_timeout(350)  # let cards finish moving
        image = Image.open(io.BytesIO(page.screenshot())).convert("RGB")
        frames.append((image.resize((960, round(image.height * 960 / image.width)), Image.LANCZOS), ms))

    def settle(count):
        page.locator(".card.running").nth(count - 1).wait_for()

    frame(1300)
    for n in range(1, len("client") + 1):
        page.fill("#search", "client"[:n])
        frame(130)
    frame(700)
    for name in ("Client Alex", "Client Sam"):
        page.get_by_role("checkbox", name=f"Select {name}").check(force=True)
        frame(600)
    frame(700)
    page.locator("#bulk").get_by_role("button", name="Open").click()
    settle(2)
    frame(1300)
    page.keyboard.press("Escape")
    page.fill("#search", "")
    settle(4)
    frame(2400)
    palette = frames[-1][0].quantize(200)  # one palette for all frames, so colors do not flicker
    images = [f.quantize(palette=palette) for f, _ in frames]
    images[0].save(OUT / "demo.gif", save_all=True, append_images=images[1:], loop=0,
                   duration=[ms for _, ms in frames], optimize=True)


BANNER = """<!doctype html><meta charset="utf-8"><style>
* { margin: 0; padding: 0; box-sizing: border-box; }
body { width: 1280px; height: 640px; overflow: hidden; position: relative; color: #eceef1; font-family: "Segoe UI", sans-serif;
  background: radial-gradient(760px 560px at 92% 30%, #ff5b2e4d, transparent 70%), radial-gradient(620px 460px at 55% 110%, #2dc4a533, transparent 70%), #121417; }
div { position: absolute; left: 62px; top: 56px; width: 500px; }
h1 { font-size: 54px; letter-spacing: -1.2px; line-height: 1.08; margin: 24px 0 16px; }
p { font-size: 27px; line-height: 1.35; color: #b6bcc6; margin-bottom: 30px; }
li { list-style: none; font-size: 21px; line-height: 1.8; }
li::before { content: ""; display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 13px; background: var(--c); }
.shot { position: absolute; left: 600px; top: 78px; width: 1000px; border-radius: 14px; box-shadow: 0 30px 80px #000c, 0 0 0 1px #ffffff1c; }
</style>
<div><img src="ROOT/icon.svg" width="92"><h1>Brave Multi-<br>Optimized Browser</h1><p>All-in-one: many accounts on one PC,<br>each in its own separate Brave.</p>
<ul><li style="--c:#ff5b2e">Cookies and logins never mix</li><li style="--c:#ffb02e">Open, close and sort many at once</li>
<li style="--c:#2dc4a5">Shared extensions, separate data</li></ul></div>
<img class="shot" src="ROOT/banner-shot.png">"""


def banner(chrome, url):
    """1280x640: the README header, also the right size for GitHub's social preview."""
    root = url.split("/?")[0]
    context = chrome.new_context(viewport={"width": 1280, "height": 640})
    context.route("**/banner-shot.png", lambda route: route.fulfill(path=OUT / "main.png"))
    context.route("**/banner", lambda route: route.fulfill(body=BANNER.replace("ROOT", root), content_type="text/html"))
    page = context.new_page()
    page.goto(root + "/banner", wait_until="networkidle")
    page.screenshot(path=OUT / "banner.png")


def icon(chrome, url):
    """The icon of BmoB.exe. Every size is drawn on its own, so small ones stay sharp."""
    root = url.split("/?")[0]
    page = chrome.new_context(viewport={"width": 256, "height": 256}).new_page()
    page.route("**/drawing", lambda route: route.fulfill(content_type="text/html", body=(
        f'<!doctype html><style>*{{margin:0}}img{{display:block}}</style><img src="{root}/icon.svg">')))
    page.goto(root + "/drawing", wait_until="networkidle")
    images = []
    for size in (256, 128, 64, 48, 40, 32, 24, 20, 16):
        page.locator("img").evaluate("(e, size) => { e.width = e.height = size; }", size)
        data = page.screenshot(omit_background=True, clip={"x": 0, "y": 0, "width": size, "height": size})
        images.append(Image.open(io.BytesIO(data)).convert("RGBA"))
    images[0].save(ICON, sizes=[i.size for i in images], append_images=images[1:])


def main():
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as root, sync_playwright() as p:
        server = make_server(demo_api(root))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/?k={server.token}"
        chrome = p.chromium.launch(channel="msedge")
        page = open_page(chrome, url)
        stills(page)
        light = open_page(chrome, url, color_scheme="light")
        light.wait_for_timeout(250)
        light.screenshot(path=OUT / "main-light.png")
        animation(page)
        banner(chrome, url)
        icon(chrome, url)
        chrome.close()
        server.shutdown()


if __name__ == "__main__":
    main()
