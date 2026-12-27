import json
import os
import tempfile
import unittest

from brave_multi import performance as perf
from brave_multi.browser import Brave
from brave_multi.performance import DEFAULTS, Machine, Performance, make_plan
from brave_multi.store import AppError


def plan(machine, **settings):
    return make_plan({**DEFAULTS, **settings}, machine)


class PlanTest(unittest.TestCase):
    def test_mode_follows_machine(self):
        for ram, threads, mode in ((3.9, 4, "light"), (7.8, 8, "light"), (31.8, 4, "light"),
                                   (15.8, 12, "balanced"), (31.8, 8, "balanced"), (31.8, 16, "full")):
            with self.subTest(ram=ram, threads=threads):
                self.assertEqual(plan(Machine(ram, threads)).mode, mode)

    def test_strong_machine_is_left_alone(self):
        p = plan(Machine(32, 16))
        self.assertEqual((p.flags, p.sleep, p.gap_ms, p.animation), ((), None, 0, "full"))

    def test_choices_override_mode(self):
        weak, strong = Machine(4, 4), Machine(32, 16)
        self.assertEqual(plan(weak, mode="full").flags, ())
        self.assertEqual(plan(weak, animation="full").animation, "full")
        self.assertIsNone(plan(weak, sleep="brave").sleep)
        self.assertEqual(plan(strong, sleep="on").sleep, 1)
        self.assertIn("--force-prefers-reduced-motion", plan(strong, animation="off").flags)
        self.assertIn("--disable-gpu", plan(strong, compat=True).flags)

    def test_hdd_opens_more_slowly(self):
        self.assertGreater(plan(Machine(32, 16, True)).gap_ms, plan(Machine(32, 16)).gap_ms)

    def test_low_memory(self):
        self.assertTrue(perf.low_memory(1, 1.1))
        self.assertTrue(perf.low_memory(10, 3.5))
        self.assertFalse(perf.low_memory(10, 13))

    def test_reads_this_machine(self):
        self.assertGreater(perf.this_machine(os.path.abspath(__file__)).ram_gb, 1)
        self.assertGreater(perf.free_ram_gb(), 0)
        self.assertFalse(perf.is_hdd("?:"))


class SettingsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name

    def test_survives_restart(self):
        Performance(self.root).save({"mode": "light", "compat": True})
        again = Performance(self.root)
        self.assertEqual(again.settings, {**DEFAULTS, "mode": "light", "compat": True})
        self.assertEqual(again.plan.mode, "light")

    def test_look_is_kept_and_does_not_change_brave(self):
        look = {"theme": "light", "accent": "#2dc4a5", "card": "small", "details": False}
        p = Performance(self.root)
        before = p.plan
        p.save(look)
        self.assertEqual(p.plan, before)
        self.assertEqual(Performance(self.root).settings, {**DEFAULTS, **look})

    def test_broken_file_uses_defaults(self):
        for text in ("{broken", '{"mode": ["x"], "sleep": 5, "compat": "yes", "la": 1, "theme": 1, "accent": "red;x", "details": 0}'):
            with open(os.path.join(self.root, "settings.json"), "w") as f:
                f.write(text)
            with self.subTest(text):
                self.assertEqual(Performance(self.root).settings, DEFAULTS)

    def test_rejects_unknown_values(self):
        p = Performance(self.root)
        for bad in ({"mode": "x"}, {"compat": 1}, {"flags": ["--x"]}, {"sleep": []},
                    {"theme": "x"}, {"accent": "red"}, {"accent": None}, {"accent": "#ff5b2e\n"}, {"details": "yes"}):
            with self.subTest(bad), self.assertRaises(AppError):
                p.save(bad)
        self.assertEqual(p.settings, DEFAULTS)
        self.assertEqual(os.listdir(self.root), [])


class TabSleepTest(unittest.TestCase):
    PROFILE = {"name": "A", "color": "#112233"}

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.path = os.path.join(self.dir, "Local State")

    def open(self, level):
        Brave._personalize(self.PROFILE, self.dir, level)
        with open(self.path, encoding="utf-8") as f:
            state = json.load(f)
        return state, state.get("performance_tuning", {}).get("high_efficiency_mode")

    def test_untouched_by_default(self):
        self.assertIsNone(self.open(None)[1])

    def test_turning_off_gives_back_the_users_setting(self):
        for own in ({}, {"state": 0, "aggressiveness": 0, "x": 1}):
            with self.subTest(own):
                with open(self.path, "w") as f:
                    json.dump({"performance_tuning": {"high_efficiency_mode": own}, "os_crypt": "K"}, f)
                for level in (2, 1):
                    self.assertEqual(self.open(level)[1], {**own, "state": 2, "aggressiveness": level})
                state, saver = self.open(None)
                self.assertEqual((saver, state["os_crypt"]), (own, "K"))
                self.assertFalse([k for k in state if k.startswith("brave_multi")])


if __name__ == "__main__":
    unittest.main()
