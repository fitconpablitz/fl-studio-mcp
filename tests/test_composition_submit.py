import unittest
from unittest import mock

from fl_studio_mcp.tools import composition
from fl_studio_mcp.utils import piano_roll


class SubmitRetryTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(piano_roll, "queue_requests", return_value=["id-1"])
        self.queue = patcher.start()
        self.addCleanup(patcher.stop)
        patcher = mock.patch.object(piano_roll, "script_primed", return_value=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = mock.patch.object(composition.time, "sleep")
        self.sleep = patcher.start()
        self.addCleanup(patcher.stop)

    def test_reposts_the_shortcut_until_the_script_answers(self):
        response = {"status": "success", "requests_processed": 1}
        with mock.patch.object(piano_roll, "trigger_script", return_value=(True, None)) as trigger:
            with mock.patch.object(
                piano_roll,
                "wait_for_response",
                side_effect=[None, None, response],
            ) as wait:
                result = composition._submit(
                    [{"action": "ping"}], auto_trigger=True, timeout=4.0, focus_piano_roll=True
                )
        self.assertEqual(trigger.call_count, 3)
        self.assertEqual(wait.call_count, 3)
        self.assertEqual(result["response"], response)
        self.assertEqual(result["trigger_attempts"], 3)
        self.assertNotIn("timed_out", result)
        # It waits between posts instead of activating FL Studio.
        self.assertEqual(self.sleep.call_count, 2)

    def test_gives_up_after_the_last_attempt_and_keeps_the_queue(self):
        with mock.patch.object(piano_roll, "trigger_script", return_value=(True, None)) as trigger:
            with mock.patch.object(piano_roll, "wait_for_response", return_value=None):
                result = composition._submit(
                    [{"action": "ping"}], auto_trigger=True, timeout=4.0, focus_piano_roll=True
                )
        self.assertEqual(trigger.call_count, composition._MAX_TRIGGER_ATTEMPTS)
        self.assertTrue(result["timed_out"])
        self.assertTrue(result["queued"])
        self.assertIn("Requests stay queued", result["next"])

    def test_does_not_repost_when_the_shortcut_cannot_be_sent(self):
        with mock.patch.object(
            piano_roll, "trigger_script", return_value=(False, "no accessibility")
        ) as trigger:
            result = composition._submit(
                [{"action": "ping"}], auto_trigger=True, timeout=4.0, focus_piano_roll=True
            )
        self.assertEqual(trigger.call_count, 1)
        self.assertFalse(result["triggered"])
        self.assertEqual(result["trigger_error"], "no accessibility")

    def test_manual_mode_only_queues(self):
        with mock.patch.object(piano_roll, "trigger_script") as trigger:
            result = composition._submit(
                [{"action": "ping"}], auto_trigger=False, timeout=4.0, focus_piano_roll=True
            )
        trigger.assert_not_called()
        self.assertEqual(self.queue.call_count, 1)
        self.assertIn("Cmd+Opt+Y", result["next"])


if __name__ == "__main__":
    unittest.main()
