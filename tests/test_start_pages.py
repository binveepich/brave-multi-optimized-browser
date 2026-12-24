import json
import os
import struct
import tempfile
import unittest

from brave_multi.browser import Brave

URL, OTHER, NEW_TAB = "https://example.com/", "https://example.org/", "chrome://newtab/"


def command(kind, body):
    return struct.pack("<HB", len(body) + 1, kind) + body


def tab(number, url, window=1):
    raw = url.encode()
    return (command(0, struct.pack("<ii", window, number))
            + command(6, struct.pack("<iiii", 0, number, 0, len(raw)) + raw + bytes(8)))


def closed(kind, number):
    return command(kind, struct.pack("<iiq", number, 0, 0))


class StartPagesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.sessions = os.path.join(self.dir, "Default", "Sessions")
        os.makedirs(self.sessions)
        self.profile = {"name": "A", "color": "#112233", "lang": "", "proxy": "", "urls": [URL]}

    def session(self, *commands, name="Session_2", version=3):
        with open(os.path.join(self.sessions, name), "wb") as f:
            f.write(b"SNSS" + struct.pack("<i", version) + b"".join(commands))

    def open(self):
        """Các địa chỉ được truyền cho Brave ở lần mở này."""
        args = Brave("app").command(self.profile, self.dir)
        Brave._personalize(self.profile, self.dir)
        return [a for a in args if a.startswith("http")]

    def test_reopening_does_not_add_another_copy(self):
        self.assertEqual(self.open(), [URL])
        self.session(tab(1, URL), tab(2, OTHER))
        self.assertEqual(self.open(), [])
        self.assertEqual(self.open(), [])

    def test_profile_from_older_version(self):
        self.session(tab(1, URL))
        self.assertEqual(self.open(), [])

    def test_opens_when_nothing_is_restored(self):
        for name, commands in {"tab trống": [tab(1, NEW_TAB)], "đã đóng tab": [tab(1, URL), closed(16, 1)],
                               "đã đóng cửa sổ": [tab(1, URL), tab(2, NEW_TAB, 2), closed(17, 1)]}.items():
            self.session(*commands)
            with self.subTest(name):
                self.assertEqual(self.open(), [URL])

    def test_only_the_newest_session_counts(self):
        self.session(tab(1, URL), name="Session_1")
        self.session(tab(1, NEW_TAB))
        self.assertEqual(self.open(), [URL])

    def test_page_added_later_opens_once(self):
        self.open()
        self.session(tab(1, URL))
        self.profile["urls"] = [URL, OTHER]
        self.assertEqual(self.open(), [OTHER])
        self.assertEqual(self.open(), [])

    def test_user_turned_restore_off_in_brave(self):
        self.session(tab(1, URL))
        with open(os.path.join(self.dir, "Default", "Secure Preferences"), "w") as f:
            json.dump({"session": {"restore_on_startup": 5}}, f)
        self.assertEqual(self.open(), [URL])

    def test_unreadable_session_does_not_duplicate(self):
        self.session(version=99)
        self.assertEqual(self.open(), [])

    def test_session_cut_off_while_writing(self):
        self.session(tab(1, URL), tab(2, OTHER)[:-5])
        self.assertEqual(self.open(), [])


if __name__ == "__main__":
    unittest.main()
