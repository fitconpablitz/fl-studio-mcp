import unittest
from unittest import mock

from fl_studio_mcp.utils import macos_keys


class MacosKeysTests(unittest.TestCase):
    def test_post_key_without_coregraphics(self):
        with mock.patch.object(macos_keys, "_quartz_libraries", return_value=None):
            self.assertFalse(macos_keys.post_key(1414, macos_keys.KEY_Y))

    def test_fl_pid_reads_pgrep(self):
        with mock.patch.object(macos_keys.subprocess, "run") as run:
            run.return_value = mock.Mock(stdout="1414\n")
            self.assertEqual(macos_keys.fl_pid(), 1414)

    def test_fl_pid_when_fl_is_not_running(self):
        with mock.patch.object(macos_keys.subprocess, "run") as run:
            run.return_value = mock.Mock(stdout="")
            self.assertIsNone(macos_keys.fl_pid())

    def test_frontmost_pid_parses_lsappinfo(self):
        with mock.patch.object(macos_keys.platform, "system", return_value="Darwin"):
            with mock.patch.object(macos_keys.subprocess, "run") as run:
                run.side_effect = [
                    mock.Mock(stdout="ASN:0x0-0x5d05d:\n"),
                    mock.Mock(stdout=" pid = 1687 !cgsConnection\n"),
                ]
                self.assertEqual(macos_keys.frontmost_pid(), 1687)

    def test_fl_foreground_compares_pids(self):
        with mock.patch.object(macos_keys, "fl_pid", return_value=1414):
            with mock.patch.object(macos_keys, "frontmost_pid", return_value=1414):
                self.assertTrue(macos_keys.fl_foreground())
            with mock.patch.object(macos_keys, "frontmost_pid", return_value=1687):
                self.assertFalse(macos_keys.fl_foreground())

    def test_fl_foreground_unknown_when_pid_missing(self):
        with mock.patch.object(macos_keys, "fl_pid", return_value=None):
            with mock.patch.object(macos_keys, "frontmost_pid", return_value=1687):
                self.assertIsNone(macos_keys.fl_foreground())


if __name__ == "__main__":
    unittest.main()
