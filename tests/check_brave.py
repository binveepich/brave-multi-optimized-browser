"""Check with a real Brave: opens a few windows on temporary data for about 45 seconds, then closes them.

python tests/check_brave.py
"""
import http.server
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from brave_multi import browser  # noqa: E402
from brave_multi.browser import Brave  # noqa: E402
from brave_multi.extensions import Extensions  # noqa: E402
from brave_multi.server import Api  # noqa: E402
from brave_multi.store import Store  # noqa: E402
from tests.test_extensions import package  # noqa: E402

PAGE = b"""<!doctype html><title>check</title><script>
const c=document.createElement('canvas');c.width=300;c.height=80;const x=c.getContext('2d');
x.font='20px Arial';x.fillStyle='#f60';x.fillRect(0,0,150,60);x.fillStyle='#069';x.fillText('check',5,40);
let canvas=0;for(const k of c.toDataURL())canvas=(canvas*31+k.charCodeAt(0))|0;
const cookie=document.cookie;if(!cookie)document.cookie='who='+Math.random()+';max-age=9999';
setTimeout(()=>fetch('/report'+location.search,{method:'POST',body:JSON.stringify(
{canvas,cookie,now:document.cookie,lang:navigator.language,
still:matchMedia('(prefers-reduced-motion: reduce)').matches,ext:document.documentElement.dataset.ext||null})}),1500)</script>"""
reports = queue.Queue()


class Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(PAGE)

    def do_POST(self):
        reports.put((self.path.split("?")[1], json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
        self.send_response(204)
        self.end_headers()

    def log_message(self, *_):
        pass


def until(what, condition, seconds=15):
    end = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > end:
            raise AssertionError("Timed out: " + what)
        time.sleep(.1)


def serve():
    web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    return web


def check_start_pages():
    """Reopen several times: start pages do not multiply and the user's own tabs stay."""
    page = f"http://127.0.0.1:{serve().server_port}/?"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
        store, brave = Store(root), Brave(os.path.join(BASE, "app"))
        api = Api(store, brave, Extensions(root))
        pid, = api.do_create(["Check tabs"], {})
        api.do_update([pid], {"urls": [page + "start"]})
        folder = store.browser_dir(pid)

        def tabs(count):
            """Names of the pages just loaded: wait for all of them, then a little longer for extra ones."""
            names = [reports.get(timeout=20)[0] for _ in range(count)]
            time.sleep(4)
            while not reports.empty():
                names.append(reports.get()[0])
            return sorted(names)

        def close():
            api.do_close(pid)
            until("Brave closes", lambda: not api.running(), 20)
            time.sleep(1)

        try:
            api.do_open(pid)
            assert tabs(1) == ["start"], "a new profile opens its start page"
            subprocess.run([brave.exe, f"--user-data-dir={folder}", page + "own"], check=True, timeout=20)
            assert tabs(1) == ["own"], "the user opens another tab"
            for _ in range(2):
                close()
                api.do_open(pid)
                found = tabs(2)
                assert found == ["own", "start"], f"each tab comes back exactly once: {found}"
            close()
            api.do_update([pid], {"urls": [page + "start", page + "new"]})
            api.do_open(pid)
            found = tabs(3)
            assert found == ["new", "own", "start"], f"a page added to the profile is opened: {found}"
            print("Passed: start pages do not multiply when reopening, and the user's tabs stay.")
        finally:
            browser.close(folder)
            time.sleep(2)


def check_windows():
    """Close a profile with several windows and reopen it: all windows, tabs and cookies are kept."""
    page = f"http://127.0.0.1:{serve().server_port}/?"
    names = {"tab1", "tab2", "window2"}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
        store, brave = Store(root), Brave(os.path.join(BASE, "app"))
        api = Api(store, brave, Extensions(root))
        pid, = api.do_create(["Window test"], {})
        api.do_update([pid], {"urls": [page + "tab1"]})
        folder = store.browser_dir(pid)

        def pages():
            try:
                return dict(reports.get(timeout=20) for _ in names)
            except queue.Empty:
                raise AssertionError("tabs were lost when closing a profile with several windows") from None

        try:
            api.do_open(pid)
            before = dict([reports.get(timeout=20)])
            for args in ([page + "tab2"], ["--new-window", page + "window2"]):
                subprocess.run([brave.exe, f"--user-data-dir={folder}", *args], check=True, timeout=20)
                before.update([reports.get(timeout=20)])
            for _ in range(2):
                api.do_close(pid)
                until("Brave closes", lambda: not api.running(), 20)
                time.sleep(1)
                with open(os.path.join(folder, "Default", "Preferences"), encoding="utf-8") as f:
                    assert json.load(f)["profile"]["exit_type"] == "Normal", "Brave không coi là tắt đột ngột"
                api.do_open(pid)
                after = pages()
                assert set(after) == names, f"all tabs reopened: {set(after)}"
                assert len(browser.main_windows(browser.find_pid(folder))) == 2, "both windows reopened"
                # The first page to load must see the cookie written last time.
                assert {p["now"] for p in before.values()} & {p["cookie"] for p in after.values()}, "cookie kept"
                before = after
            print("Passed: closing a profile with several windows and reopening it keeps all windows, tabs and cookies.")
        finally:
            browser.close(folder)
            time.sleep(2)


def main():
    web = serve()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
        store, extensions = Store(root), Extensions(root)
        api = Api(store, Brave(os.path.join(BASE, "app")), extensions)
        ext = extensions.add(package({"manifest_version": 3, "name": "Check", "version": "1", "content_scripts": [
            {"matches": ["http://127.0.0.1/*"], "js": ["c.js"]}]},
            **{"c.js": "document.documentElement.dataset.ext=chrome.runtime.id"}), True)
        api.do_performance({"mode": "full"})
        a, b = api.do_create(["Check A", "Check B"], {})
        api.do_update([a], {"lang": "fr"})
        api.do_update([b], {"ext_off": [ext]})
        for pid in (a, b):
            api.do_update([pid], {"urls": [f"http://127.0.0.1:{web.server_port}/?{pid}"]})
        dirs = [store.browser_dir(p) for p in (a, b)]

        def visit(*ids):
            # Brave restores the old tabs too, so extra reports may be left from the last time.
            while not reports.empty():
                reports.get()
            for pid in ids:
                api.do_open(pid)
            return dict(reports.get(timeout=20) for _ in ids)

        def close(*ids):
            for pid in ids:
                api.do_close(pid)
            until("Brave closes", lambda: not api.running(), 20)

        def saver():
            with open(os.path.join(dirs[0], "Local State"), encoding="utf-8") as f:
                state = json.load(f)
            mode = state.get("performance_tuning", {}).get("high_efficiency_mode", {})
            return mode.get("state"), mode.get("aggressiveness")

        try:
            first = visit(a, b)
            print(json.dumps(first, indent=1))
            assert set(api.running()) == {a, b}, "running profiles are detected"
            assert browser.find_pid(dirs[0]) != browser.find_pid(dirs[1]), "one process per profile"
            assert first[a]["cookie"] == first[b]["cookie"] == "", "a new profile has no cookies"
            assert first[a]["now"] != first[b]["now"], "cookies are separate"
            assert first[a]["canvas"] != first[b]["canvas"], "canvas differs"
            assert first[a]["lang"].startswith("fr") and not first[b]["lang"].startswith("fr"), "own language"
            assert (first[a]["ext"], first[b]["ext"]) == (ext, None), "shared extension, can be turned off per profile"
            assert api.do_tile() == 2, "windows are arranged"
            close(a, b)
            until("lock is released", lambda: not browser.find_pid(dirs[0]))
            second = visit(a)[a]
            assert first[a]["now"] in second["cookie"], "cookies survive closing and reopening"
            close(a)
            time.sleep(1)
            with open(os.path.join(dirs[0], "Default", "Preferences"), encoding="utf-8") as f:
                prefs = json.load(f)
            assert prefs["profile"]["name"] == "Check A" and prefs["brave_multi_color"], "name and color in Brave"
            own = saver()
            api.do_performance({"mode": "light"})
            assert visit(a)[a]["still"], "Light mode tells websites to reduce motion"
            close(a)
            time.sleep(1)
            assert saver() == (2, 2), "Light mode puts tabs to sleep"
            api.do_performance({"mode": "full"})
            third = visit(a)[a]
            assert third["still"] == first[a]["still"], "back to Full mode"
            close(a)
            time.sleep(1)
            assert saver() == own, "the user's tab sleep setting is given back"
            assert not api.crashed, "a normal close is not reported as a crash"
            api.do_trash(a)
            api.do_restore(a)
            print("Passed: isolation, name and color, kept session, shared extension, language, close, arrange, modes, trash.")
        finally:
            for d in dirs:
                browser.close(d)
            time.sleep(2)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
    check_start_pages()
    check_windows()
