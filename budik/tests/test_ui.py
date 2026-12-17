# Tests of ui.py, state_nvm.py and next_alarm on the PC: python tests/test_ui.py
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "circuitpy"))

import state_nvm  # noqa: E402
from alarm import DAYS_ALL, DAYS_ONCE, DAYS_WEEKEND, DAYS_WORK, Alarm, next_alarm  # noqa: E402
from clock_tz import _days_from_civil  # noqa: E402
from ui import CANCEL, PRESS, REPEAT, SAVE, AlarmEditor  # noqa: E402

MONDAY = _days_from_civil(2026, 11, 30)


def local_s(day, hour, minute):
    return day * 86400 + hour * 3600 + minute * 60


class EditorTest(unittest.TestCase):
    def test_full_edit(self):
        alarm = Alarm(False, 6, 30, DAYS_WORK)
        ed = AlarmEditor(0, alarm, 0)
        self.assertEqual(ed.text(), (" 630", True))
        ed.on_button("BACKWARD", PRESS, 0)
        ed.on_button("BACKWARD", REPEAT, 0)
        for _ in range(31):
            ed.on_button("FORWARD", REPEAT, 0)
        self.assertEqual(ed.text(), (" 801", True))
        self.assertIsNone(ed.on_button("ALARM1", PRESS, 0))
        self.assertEqual(ed.text(), ("1-5 ", False))
        ed.on_button("FORWARD", PRESS, 0)
        ed.on_button("FORWARD", REPEAT, 0)  # day choice does not repeat while held
        self.assertEqual(ed.days, DAYS_WEEKEND)
        ed.on_button("BACKWARD", PRESS, 0)
        ed.on_button("BACKWARD", PRESS, 0)
        self.assertEqual(ed.text(), ("OncE", False))
        ed.on_button("BACKWARD", PRESS, 0)
        self.assertEqual(ed.days, DAYS_ALL)
        self.assertEqual(ed.on_button("ALARM2", PRESS, 0), SAVE)
        ed.apply(alarm)
        self.assertEqual((alarm.enabled, alarm.hour, alarm.minute, alarm.days),
                         (True, 8, 1, DAYS_ALL))

    def test_wrap(self):
        ed = AlarmEditor(1, Alarm(False, 23, 59), 0)
        ed.on_button("BACKWARD", PRESS, 0)
        ed.on_button("FORWARD", PRESS, 0)
        self.assertEqual((ed.hour, ed.minute), (0, 0))

    def test_cancel_and_timeout(self):
        alarm = Alarm(False, 6, 30)
        ed = AlarmEditor(0, alarm, 0)
        ed.on_button("BACKWARD", PRESS, 0)
        self.assertEqual(ed.on_button("RADIO", PRESS, 1000), CANCEL)
        self.assertEqual(alarm.hour, 6)
        ed = AlarmEditor(0, alarm, 0)
        ed.on_button("FORWARD", PRESS, 20000)
        self.assertFalse(ed.expired(49999))
        self.assertTrue(ed.expired(50000))

    def test_ignores_short_long(self):
        ed = AlarmEditor(0, Alarm(), 0)
        self.assertIsNone(ed.on_button("ALARM1", "short", 0))
        self.assertIsNone(ed.on_button("ALARM1", "long", 0))
        self.assertEqual(ed.step, "time")


class NvmTest(unittest.TestCase):
    def state(self):
        return [Alarm(True, 6, 30, DAYS_WORK), Alarm(False, 23, 59, DAYS_ALL)], 70

    def test_roundtrip(self):
        nvm = bytearray(256)
        store = state_nvm.Store(nvm)
        self.assertIsNone(store.load())
        alarms, volume = self.state()
        self.assertTrue(store.save(alarms, volume))
        self.assertFalse(store.save(alarms, volume))  # nothing written without a change
        loaded = state_nvm.Store(nvm).load()
        self.assertEqual([repr(a) for a in loaded[0]], [repr(a) for a in alarms])
        self.assertEqual(loaded[1], 70)
        self.assertTrue(store.save(alarms, 30))
        self.assertEqual(state_nvm.Store(nvm).load()[1], 30)

    def test_corrupt(self):
        nvm = bytearray(256)
        state_nvm.Store(nvm).save(*self.state())
        for pos in range(state_nvm.SIZE):
            bad = bytearray(nvm)
            bad[pos] ^= 0x01
            self.assertIsNone(state_nvm.decode(bad), pos)
        self.assertIsNone(state_nvm.decode(bytes([0xFF]) * 64))  # empty flash

    def test_once_roundtrip(self):
        alarms = [Alarm(True, 5, 45, DAYS_ONCE), Alarm(False, 7, 0, DAYS_WEEKEND)]
        loaded = state_nvm.decode(state_nvm.encode(alarms, 50))
        self.assertEqual([repr(a) for a in loaded[0]], [repr(a) for a in alarms])

    def test_range_check(self):
        alarms, _ = self.state()
        alarms[0].hour = 24
        self.assertIsNone(state_nvm.decode(state_nvm.encode(alarms, 50)))
        alarms[0].hour = 6
        self.assertIsNone(state_nvm.decode(state_nvm.encode(alarms, 101)))


class NextAlarmTest(unittest.TestCase):
    def test_next(self):
        alarms = [Alarm(True, 6, 30, DAYS_WORK), Alarm(True, 8, 0, DAYS_WEEKEND)]
        # Monday 5:00 -> alarm 1 today
        self.assertEqual(next_alarm(alarms, local_s(MONDAY, 5, 0)), (0, local_s(MONDAY, 6, 30)))
        # Friday 7:00 -> alarm 2 on Saturday
        self.assertEqual(next_alarm(alarms, local_s(MONDAY + 4, 7, 0)),
                         (1, local_s(MONDAY + 5, 8, 0)))
        # The minute currently ringing does not count
        self.assertEqual(next_alarm(alarms, local_s(MONDAY, 6, 30)),
                         (0, local_s(MONDAY + 1, 6, 30)))

    def test_once_any_day(self):
        alarms = [Alarm(True, 6, 0, DAYS_ONCE)]
        # Saturday 7:00 -> Sunday 6:00
        self.assertEqual(next_alarm(alarms, local_s(MONDAY + 5, 7, 0)),
                         (0, local_s(MONDAY + 6, 6, 0)))

    def test_none(self):
        self.assertIsNone(next_alarm([Alarm(False), Alarm(False)], local_s(MONDAY, 5, 0)))
        self.assertIsNone(next_alarm([Alarm(True)], None))

    def test_week_ahead(self):
        alarms = [Alarm(True, 6, 0, DAYS_WEEKEND)]
        # Sunday 7:00 -> not until next Saturday
        self.assertEqual(next_alarm(alarms, local_s(MONDAY + 6, 7, 0)),
                         (0, local_s(MONDAY + 12, 6, 0)))


if __name__ == "__main__":
    unittest.main()
