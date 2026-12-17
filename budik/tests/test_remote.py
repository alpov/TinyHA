# Tests of remote.py on the PC: python tests/test_remote.py
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "circuitpy"))
sys.path.insert(0, os.path.dirname(__file__))

from remote import MAX_WAIT_MS, Remote  # noqa: E402
from test_outdoor import EXAMPLE, FakePool, http  # noqa: E402


def example_config():
    with open(EXAMPLE, encoding="utf-8") as file:
        return json.load(file)["remote"]


class RemoteTest(unittest.TestCase):
    def test_example_actions(self):
        pool = FakePool()
        remote = Remote(example_config(), pool)
        expected = {
            ("BACKWARD", "short"): b"action=close",
            ("BACKWARD", "long"): b"action=down",
            ("FORWARD", "short"): b"action=open",
            ("FORWARD", "long"): b"action=up",
        }
        for (name, kind), action in expected.items():
            pool.response = http("OK")
            self.assertTrue(remote.request(name, kind, 0))
            self.assertTrue(remote.pending)
            self.assertTrue(remote.run(True, 100))
            self.assertFalse(remote.pending)
            self.assertTrue(pool.request.startswith(
                b"GET /setBlinds.php?dev=10&" + action + b" HTTP/1.0\r\n"))
            self.assertIn(b"\r\nHost: tinyha.lan\r\n", pool.request)
            self.assertEqual(pool.connected, ("192.168.1.3", 80))

    def test_other_events_ignored(self):
        remote = Remote(example_config(), FakePool())
        for name, kind in (("BACKWARD", "press"), ("FORWARD", "repeat"), ("RADIO", "short")):
            self.assertFalse(remote.request(name, kind, 0))
        self.assertFalse(remote.pending)

    def test_missing_key_no_action(self):
        remote = Remote({"plus_short": "http://192.168.1.3/x.php"}, FakePool())
        self.assertTrue(remote.handles("FORWARD", "short"))
        self.assertFalse(remote.handles("BACKWARD", "short"))
        self.assertFalse(remote.request("FORWARD", "long", 0))

    def test_last_press_wins(self):
        pool = FakePool(http("OK"))
        remote = Remote(example_config(), pool)
        remote.request("FORWARD", "short", 0)
        remote.request("BACKWARD", "short", 10)
        self.assertTrue(remote.run(True, 20))
        self.assertIn(b"action=close", pool.request)

    def test_failures(self):
        # The response is not checked, only a connection error fails
        remote = Remote(example_config(), FakePool(http("x", "500 Internal Server Error")))
        remote.request("FORWARD", "short", 0)
        self.assertTrue(remote.run(True, 0))
        self.assertFalse(remote.pending)
        pool = FakePool(fail=True)
        remote = Remote(example_config(), pool)
        remote.request("FORWARD", "short", 0)
        self.assertFalse(remote.run(True, 0))
        self.assertEqual(len(pool.lookups), 1)
        remote.request("FORWARD", "short", 0)
        remote.run(True, 0)
        self.assertEqual(len(pool.lookups), 2)  # address resolved again after an error

    def test_no_wifi_or_too_late(self):
        pool = FakePool(http("OK"))
        remote = Remote(example_config(), pool)
        remote.request("FORWARD", "short", 0)
        self.assertFalse(remote.run(False, 0))
        remote.request("FORWARD", "short", 0)
        self.assertFalse(remote.run(True, MAX_WAIT_MS + 1))
        self.assertFalse(hasattr(pool, "request"))  # nothing sent

    def test_bad_url(self):
        with self.assertRaises(ValueError):
            Remote({"plus_short": "https://ha.example/x.php"}, FakePool())


if __name__ == "__main__":
    unittest.main()
