import http.client
import json
import tempfile
import threading
import unittest
from unittest import mock

from brave_multi import browser
from brave_multi.browser import Brave
from brave_multi.extensions import Extensions
from brave_multi.server import Api, make_server
from brave_multi.store import AppError, Store


class ServerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.running = set()
        for name, fake in (("find_pid", lambda d: 1 if d in self.running else None), ("focus", lambda d: True)):
            patcher = mock.patch.object(browser, name, fake)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.store = Store(tmp.name)
        self.server = make_server(Api(self.store, Brave(tmp.name), Extensions(tmp.name)))
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": .01}, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, method, path, body=None, token=None, host=None):
        c = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        headers = {"X-Token": self.server.token if token is None else token}
        if host:
            headers["Host"] = host
        c.request(method, path, None if body is None else json.dumps(body), headers)
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, json.loads(data) if r.getheader("Content-Type").startswith("application/json") else data

    def test_requires_token_and_local_host(self):
        for kw in ({"token": ""}, {"token": "é"}, {"host": "evil.example"}):
            self.assertEqual(self.call("GET", "/api/state", **kw)[0], 403)
            self.assertEqual(self.call("POST", "/api/create", {"names": ["A"], "fields": {}}, **kw)[0], 403)
        self.assertEqual(self.store.profiles, {})
        self.assertEqual(self.call("GET", "/", token="")[0], 200)

    def test_post_does_not_accept_token_in_url(self):
        self.assertEqual(self.call("POST", f"/api/create?k={self.server.token}", {"names": ["A"]}, token="")[0], 403)

    def test_life_cycle(self):
        status, reply = self.call("POST", "/api/create", {"names": ["A"], "fields": {"mark": "M"}})
        self.assertEqual(status, 200)
        pid, = reply["result"]
        self.assertEqual(self.call("GET", "/api/state")[1]["profiles"][0]["mark"], "M")
        self.running.add(self.store.browser_dir(pid))
        self.assertTrue(self.call("GET", "/api/state")[1]["profiles"][0]["running"])
        self.assertEqual(self.call("POST", "/api/trash", {"id": pid})[0], 400)
        self.running.clear()
        self.assertEqual(self.call("POST", "/api/trash", {"id": pid})[0], 200)
        self.assertEqual(len(self.call("GET", "/api/state")[1]["trash"]), 1)

    def test_bad_requests(self):
        for path, body in (("create", {"x": 1}), ("create", []), ("open", {"id": "../x"}), ("avatar", {"id": "x", "data": "%"})):
            self.assertEqual(self.call("POST", "/api/" + path, body)[0], 400, path)
        self.assertEqual(self.call("POST", "/api/nope", {})[0], 404)
        self.assertEqual(self.call("GET", "/../store.py")[0], 404)

    def test_performance_settings(self):
        self.assertEqual(self.call("POST", "/api/performance", {"changes": {"mode": "light"}})[0], 200)
        shown = self.call("GET", "/api/state")[1]["performance"]
        self.assertEqual((shown["settings"]["mode"], shown["plan"]["mode"]), ("light", "light"))
        self.assertEqual(self.call("POST", "/api/performance", {"changes": {"mode": "x"}})[0], 400)
        self.assertTrue(self.call("POST", "/api/memory", {"count": 10 ** 6})[1]["result"]["low"])

    def test_reports_brave_that_dies_right_after_opening(self):
        pid, = self.store.create(["A"])
        api = self.server.api
        for code, running, crashed in ((0, False, []), (1, True, []), (1, False, [pid])):
            with self.subTest(code=code, running=running):
                self.running = {self.store.browser_dir(pid)} if running else set()
                process = mock.Mock()
                process.wait.return_value = code
                api._watch(pid, process)
                self.assertEqual(self.call("GET", "/api/state")[1]["crashed"], crashed)
        self.call("POST", "/api/dismiss")
        self.assertEqual(api.state()["crashed"], [])


class CommandTest(unittest.TestCase):
    def test_proxy_and_extensions(self):
        profile = {"name": "A", "lang": "vi", "proxy": "socks5://h.example:1", "urls": ["https://a.example"]}
        args = Brave("app").command(profile, "D", ["E1", "E2"], ("--x",))
        for arg in ("--x", "--user-data-dir=D", "--lang=vi", "--proxy-server=socks5://h.example:1", "--load-extension=E1,E2"):
            self.assertIn(arg, args)
        self.assertTrue(any("webrtc" in a for a in args))
        self.assertEqual(args[-1], "https://a.example")
        with self.assertRaises(AppError):
            Brave("app").command(profile, "D", ["a,b"])
