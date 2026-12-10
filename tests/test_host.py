import unittest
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

    def test_save_project_posts_cmd_s_without_activating_fl(self):
        with mock.patch.object(host, "is_macos", return_value=True):
            with mock.patch.object(host, "fl_is_running", return_value=True):
                with mock.patch.object(host.macos_keys, "fl_pid", return_value=1414):
                    with mock.patch.object(host.macos_keys, "post_key") as post:
                        post.return_value = True
                        result = host.save_project()
        self.assertEqual(result, {"saved": True, "method": "cmd+s", "foreground": False})
        post.assert_called_once_with(1414, host.macos_keys.KEY_S, host.macos_keys.MOD_COMMAND)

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

    def test_responsible_app_resolves_bundle_id_from_helper_path(self):
        helper = (
            "  962 /Users/x/Library/Application Support/ai.opencode.desktop/"
            "cli/2.4.5-arm64/opencode-cli"
        )
        with mock.patch.object(host, "is_macos", return_value=True):
            with mock.patch.object(host, "_run") as run:
                run.side_effect = [
                    mock.Mock(returncode=0, stdout=helper),
                    mock.Mock(returncode=0, stdout="     1 /sbin/launchd"),
                ]
                with mock.patch.object(
                    host, "_app_bundle_for_id", return_value="/Applications/OpenCode.app"
                ) as resolve:
                    result = host.responsible_app_path()
        self.assertEqual(result, "/Applications/OpenCode.app")
        resolve.assert_called_once_with("ai.opencode.desktop")

    def test_responsible_app_prefers_ancestor_bundle(self):
        with mock.patch.object(host, "is_macos", return_value=True):
            with mock.patch.object(host, "_run") as run:
                run.return_value = mock.Mock(
                    returncode=0,
                    stdout="  962 /Applications/SomeApp.app/Contents/MacOS/SomeApp",
                )
                result = host.responsible_app_path()
        self.assertEqual(result, "/Applications/SomeApp.app")

    def test_accessibility_hint_names_the_app(self):
        with mock.patch.object(host, "is_macos", return_value=True):
            with mock.patch.object(
                host, "responsible_app_path", return_value="/Applications/OpenCode.app"
            ):
                hint = host.accessibility_hint("Do it now.")
        self.assertIn("/Applications/OpenCode.app", hint)
        self.assertIn("Accessibility", hint)
        self.assertTrue(hint.endswith("Do it now."))

    def test_accessibility_hint_without_app_bundle(self):
        with mock.patch.object(host, "is_macos", return_value=True):
            with mock.patch.object(host, "responsible_app_path", return_value=None):
                hint = host.accessibility_hint()
        self.assertIn("the app running the MCP server", hint)


if __name__ == "__main__":
    unittest.main()
