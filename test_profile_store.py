import json
import os
import tempfile
import unittest
from unittest import mock

from profile_store import ProfileStore, StoreError, parse_urls


class StoreTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = ProfileStore(tmp.name)
        self.running = False
        patcher = mock.patch.object(ProfileStore, "is_running", lambda _: self.running)
        patcher.start()
        self.addCleanup(patcher.stop)

    def state(self):
        with open(self.store.local_state, encoding="utf-8") as f:
            return json.load(f)

    def write_state(self, state):
        os.makedirs(self.store.data_dir, exist_ok=True)
        with open(self.store.local_state, "w", encoding="utf-8") as f:
            json.dump(state, f)

    def test_first_run_without_data(self):
        self.assertEqual(self.store.list(), [])
        ids = self.store.create(["Việc", " ", "Nhà"], group="G")
        self.assertEqual(len(ids), 2)
        self.assertEqual({p.name for p in self.store.list()}, {"Việc", "Nhà"})
        self.assertEqual(self.state()["profile"]["info_cache"][ids[0]]["name"], "Việc")

    def test_keeps_changes_brave_made_meanwhile(self):
        self.store.create(["A"])
        state = self.state()
        state["brave_setting"] = 1
        self.write_state(state)
        self.store.create(["B"])
        self.assertEqual(self.state()["brave_setting"], 1)

    def test_running_brave_defers_names(self):
        a, = self.store.create(["A"])
        before = self.state()
        self.running = True
        self.store.update([a], name="A2")
        self.store.create(["B"])
        self.assertEqual(self.state(), before)
        self.assertEqual([p.name for p in self.store.list()], ["A2", "B"])
        self.running = False
        self.assertTrue(self.store.sync())
        names = [i["name"] for i in self.state()["profile"]["info_cache"].values()]
        self.assertEqual(sorted(names), ["A2", "B"])

    def test_rename_updates_preferences(self):
        a, = self.store.create(["A"])
        prefs = os.path.join(self.store.data_dir, a, "Preferences")
        os.makedirs(os.path.dirname(prefs))
        with open(prefs, "w") as f:
            json.dump({"profile": {"name": "A", "x": 1}}, f)
        self.store.update([a], name="Mới")
        with open(prefs, encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"profile": {"name": "Mới", "x": 1}})

    def test_bulk_group_keeps_names(self):
        ids = self.store.create(["A", "B"])
        self.store.update(ids, group="G", pinned=True)
        self.assertEqual([(p.name, p.group, p.pinned) for p in self.store.list()],
                         [("A", "G", True), ("B", "G", True)])

    def test_delete_moves_to_trash(self):
        a, b = self.store.create(["A", "B"])
        os.makedirs(os.path.join(self.store.data_dir, a))
        self.store.delete([a, b])  # b chưa có thư mục
        self.assertEqual(self.store.list(), [])
        self.assertEqual(len(os.listdir(self.store.trash_dir)), 1)

    def test_delete_refused_while_running_or_unknown(self):
        a, = self.store.create(["A"])
        with self.assertRaises(StoreError):
            self.store.delete([".."])
        self.running = True
        with self.assertRaises(StoreError):
            self.store.delete([a])
        self.assertEqual(len(self.store.list()), 1)

    def test_delete_rolls_back(self):
        a, = self.store.create(["A"])
        folder = os.path.join(self.store.data_dir, a)
        os.makedirs(folder)
        with mock.patch.object(ProfileStore, "_save_state", side_effect=StoreError("x")):
            with self.assertRaises(StoreError):
                self.store.delete([a])
        self.assertTrue(os.path.isdir(folder))
        self.assertEqual(len(self.store.list()), 1)

    def test_corrupt_state_is_never_overwritten(self):
        os.makedirs(self.store.data_dir)
        with open(self.store.local_state, "w") as f:
            f.write("{broken")
        with self.assertRaises(StoreError):
            self.store.create(["A"])
        with open(self.store.local_state) as f:
            self.assertEqual(f.read(), "{broken")

    def test_urls(self):
        self.assertEqual(parse_urls("a.com\nhttp://b.vn/x"), ["https://a.com", "http://b.vn/x"])
        for bad in ("file:///c:/x", "javascript://x", "https://"):
            with self.assertRaises(StoreError):
                parse_urls(bad)


if __name__ == "__main__":
    unittest.main()
