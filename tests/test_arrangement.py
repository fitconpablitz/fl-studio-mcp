import unittest
from unittest import mock

from fl_studio_mcp.tools import arrangement


class ArrangementToolTests(unittest.TestCase):
    def test_default_sections_shape(self):
        self.assertEqual(len(arrangement.DEFAULT_SECTIONS), 5)
        self.assertEqual(arrangement.DEFAULT_SECTIONS[0], {"name": "Intro", "bars": 4})
        self.assertEqual(sum(s["bars"] for s in arrangement.DEFAULT_SECTIONS), 20)


if __name__ == "__main__":
    unittest.main()
