import unittest
from unittest import mock

from brave_multi import browser


class CloseTest(unittest.TestCase):
    def close(self, windows):
        """windows: {hwnd: (owner window, always on top)}, from top to bottom."""
        with mock.patch.object(browser, "find_pid", return_value=1), \
                mock.patch.object(browser, "windows_of", return_value=list(windows)), \
                mock.patch.object(browser, "user32") as user32:
            user32.GetWindow.side_effect = lambda w, _: windows[w][0]
            user32.GetWindowLongW.side_effect = lambda w, _: 0x0100 | (browser.WS_EX_TOPMOST if windows[w][1] else 0)
            browser.close("x")
            return [c.args for c in user32.PostMessageW.call_args_list]

    def test_exit_is_sent_once_to_a_main_window(self):
        dialog, video, first, second = 1, 2, 3, 4
        sent = self.close({dialog: (first, False), video: (None, True), first: (None, False), second: (None, False)})
        self.assertEqual(sent, [(first, browser.WM_COMMAND, browser.IDC_EXIT, 0)])

    def test_always_on_top_brave_still_closes(self):
        self.assertEqual(len(self.close({1: (None, True)})), 1)


if __name__ == "__main__":
    unittest.main()
