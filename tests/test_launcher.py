import os
import subprocess
import sys
import unittest
from unittest import mock

import brave_multi
from brave_multi import launcher

SOURCE = os.path.dirname(os.path.dirname(os.path.abspath(brave_multi.__file__)))


class BaseFolderTest(unittest.TestCase):
    def base(self, setup):
        code = f"import sys; {setup}; import brave_multi; print(brave_multi.BASE)"
        return subprocess.run([sys.executable, "-c", code], cwd=SOURCE, check=True,
                              capture_output=True, text=True).stdout.strip()

    def test_source_folder(self):
        self.assertEqual(brave_multi.BASE, SOURCE)

    def test_packaged_version_uses_the_folder_of_the_exe(self):
        setup = "import os; sys.frozen = True; sys.executable = os.path.join('X:' + os.sep, 'BmoB', 'BmoB.exe')"
        self.assertEqual(self.base(setup), os.path.join("X:" + os.sep, "BmoB"))


class LauncherTest(unittest.TestCase):
    def run_with(self, args, installed):
        with mock.patch.object(launcher, "Performance"), mock.patch.object(launcher, "Brave") as brave, \
                mock.patch.object(launcher.fetch, "main") as fetch, \
                mock.patch.object(launcher.manager, "main") as manager, \
                mock.patch.object(launcher, "message"):
            brave.return_value.installed = installed
            launcher.run(args)
        return fetch.call_args_list, manager.call_args_list

    def test_first_start_gets_brave_then_opens(self):
        self.assertEqual(self.run_with([], False), ([mock.call(False)], [mock.call(False)]))

    def test_later_starts_only_open(self):
        self.assertEqual(self.run_with([], True), ([], [mock.call(False)]))
        self.assertEqual(self.run_with(["--compat"], True), ([], [mock.call(True)]))

    def test_update_does_not_open(self):
        self.assertEqual(self.run_with(["--update"], True), ([mock.call(True)], []))

    def test_errors_are_shown_to_the_user(self):
        with mock.patch.object(launcher, "run", side_effect=OSError("boom")), \
                mock.patch.object(launcher, "message") as message:
            with self.assertRaises(SystemExit):
                launcher.main([])
        message.assert_called_once_with("boom", 0x10)


if __name__ == "__main__":
    unittest.main()
