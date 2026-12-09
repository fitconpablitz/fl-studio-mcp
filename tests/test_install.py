import unittest

from fl_studio_mcp.utils.install import packaged_controller_text


class InstallTests(unittest.TestCase):
    def test_packaged_controller_contains_dispatch(self):
        text = packaged_controller_text()
        self.assertIn("def OnMidiMsg", text)
        self.assertIn("def _dispatch", text)
        self.assertIn("arrangement.sections", text)


if __name__ == "__main__":
    unittest.main()
