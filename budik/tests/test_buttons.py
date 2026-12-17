# Debouncer tests of buttons.py on the PC: python tests/test_buttons.py
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "circuitpy"))


class FakeAnalogIn:
    def __init__(self, pin):
        self.value = 65535


# CircuitPython modules that do not exist on the PC
sys.modules["analogio"] = types.SimpleNamespace(AnalogIn=FakeAnalogIn)
sys.modules["hw_pins"] = types.SimpleNamespace(BTN_A="A", BTN_B="B")

from buttons import LADDER_A, LONG, PRESS, SHORT, _Ladder  # noqa: E402

IDLE = 65535
SCAN = 12  # loop period measured on the board [ms]
SNOOZE = dict(LADDER_A)["SNOOZE"]
FORWARD = dict(LADDER_A)["FORWARD"]


def run(values):
    """One scan per value, returns events."""
    ladder = _Ladder("A", LADDER_A)
    events = []
    for i, value in enumerate(values):
        ladder._adc.value = value
        ladder.scan(i * SCAN, events)
    return events


class DebounceTest(unittest.TestCase):
    def test_short_tap_two_scans(self):
        # Tap ~24 ms = 2 scans
        events = run([IDLE, SNOOZE, SNOOZE, IDLE, IDLE, IDLE])
        self.assertEqual(events, [("SNOOZE", PRESS), ("SNOOZE", SHORT)])

    def test_single_scan_ignored(self):
        # Average caught on an edge or a bounce = one scan
        self.assertEqual(run([IDLE, FORWARD, IDLE, IDLE, IDLE]), [])

    def test_bounce_restarts(self):
        events = run([IDLE, SNOOZE, IDLE, SNOOZE, SNOOZE, IDLE, IDLE])
        self.assertEqual(events, [("SNOOZE", PRESS), ("SNOOZE", SHORT)])

    def test_release_needs_two_scans(self):
        # One scan without a button in the middle of a hold does not end the press
        events = run([IDLE, SNOOZE, SNOOZE, IDLE, SNOOZE, SNOOZE])
        self.assertEqual(events, [("SNOOZE", PRESS)])

    def test_long(self):
        scans = 1000 // SCAN + 3
        events = run([IDLE] + [SNOOZE] * scans + [IDLE, IDLE])
        kinds = [kind for _, kind in events if kind != "repeat"]
        self.assertEqual(kinds, [PRESS, LONG])


if __name__ == "__main__":
    unittest.main()
