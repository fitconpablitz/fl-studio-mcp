import unittest
from pathlib import Path
from unittest import mock

from fl_studio_mcp.utils import host


class HostTests(unittest.TestCase):
    def test_open_project_missing_file(self):
        with mock.patch.object(host, "is_macos", return_value=True):
            result = host.open_project("/nope/missing.flp")
        self.assertIn("error", result)

    def test_save_project_when_not_running(self):
        with mock.patch.object(host, "is_macos", return_value=True):
            with mock.patch.object(host, "fl_is_running", return_value=False):
                result = host.save_project()
        self.assertEqual(result["error"], "FL Studio is not running.")

    def test_open_project_uses_open_command(self):
        with mock.patch.object(host, "is_macos", return_value=True):
            with mock.patch.object(host, "fl_app_name", return_value="FL Studio 2026"):
                with mock.patch.object(host.Path, "exists", return_value=True):
                    with mock.patch.object(host, "_run") as run:
                        run.return_value = mock.Mock(returncode=0, stderr="")
                        result = host.open_project("~/song.flp")
        self.assertTrue(result["opened"].endswith("song.flp"))
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[:3], ["open", "-a", "FL Studio 2026"])


if __name__ == "__main__":
    unittest.main()
