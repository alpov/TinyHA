# Tests of alarm.py on the PC: python tests/test_alarm.py
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "circuitpy"))

from alarm import (DAYS_ALL, DAYS_ONCE, DAYS_WEEKEND, DAYS_WORK, IDLE, RINGING, SNOOZE, START, STOP,  # noqa: E402
                   Alarm, AlarmClock)
from clock_tz import _days_from_civil  # noqa: E402

MIN_MS = 60 * 1000
# 2026-11-30 is a Monday
MONDAY = _days_from_civil(2026, 11, 30)


def local_s(day, hour, minute, second=0):
    return day * 86400 + hour * 3600 + minute * 60 + second


def make(*alarms, snooze=5):
    return AlarmClock(list(alarms), snooze)


class AlarmTest(unittest.TestCase):
    def test_fires_on_workday(self):
        ac = make(Alarm(True, 6, 30, DAYS_WORK))
        self.assertIsNone(ac.update(local_s(MONDAY, 6, 29, 59), 0))
        self.assertEqual(ac.update(local_s(MONDAY, 6, 30), 0), START)
        self.assertEqual((ac.state, ac.active), (RINGING, 0))

    def test_days(self):
        for days, fires in ((DAYS_WORK, (1, 1, 1, 1, 1, 0, 0)),
                            (DAYS_WEEKEND, (0, 0, 0, 0, 0, 1, 1)),
                            (DAYS_ALL, (1,) * 7)):
            for offset in range(7):
                ac = make(Alarm(True, 7, 0, days))
                action = ac.update(local_s(MONDAY + offset, 7, 0), 0)
                self.assertEqual(action == START, bool(fires[offset]), (days, offset))

    def test_disabled_and_no_time(self):
        ac = make(Alarm(False, 6, 30, DAYS_ALL))
        self.assertIsNone(ac.update(local_s(MONDAY, 6, 30), 0))
        ac = make(Alarm(True, 6, 30, DAYS_ALL))
        self.assertIsNone(ac.update(None, 0))

    def test_time_jump_forward_within_window(self):
        ac = make(Alarm(True, 6, 30, DAYS_ALL))
        self.assertIsNone(ac.update(local_s(MONDAY, 6, 29, 50), 0))
        self.assertEqual(ac.update(local_s(MONDAY, 6, 31, 10), 0), START)

    def test_late_start_outside_window(self):
        ac = make(Alarm(True, 6, 30, DAYS_ALL))
        self.assertIsNone(ac.update(local_s(MONDAY, 6, 32), 0))

    def test_no_double_fire_after_jump_back(self):
        ac = make(Alarm(True, 6, 30, DAYS_ALL))
        self.assertEqual(ac.update(local_s(MONDAY, 6, 30, 5), 0), START)
        self.assertEqual(ac.dismiss(), STOP)
        # Time sync moves the time back before the alarm
        self.assertIsNone(ac.update(local_s(MONDAY, 6, 29, 58), 1000))
        self.assertIsNone(ac.update(local_s(MONDAY, 6, 30, 1), 2000))
        self.assertEqual(ac.state, IDLE)
        # Next day again
        self.assertEqual(ac.update(local_s(MONDAY + 1, 6, 30), 3000), START)

    def test_midnight_window(self):
        ac = make(Alarm(True, 23, 59, DAYS_WORK))
        # Monday 23:59 skipped by a jump, Tuesday 0:00 still in the window
        self.assertEqual(ac.update(local_s(MONDAY + 1, 0, 0, 30), 0), START)
        # Sunday 23:59 does not ring, nor does the window across midnight into Monday
        ac = make(Alarm(True, 23, 59, DAYS_WORK))
        self.assertIsNone(ac.update(local_s(MONDAY, 0, 0, 30), 0))

    def test_snooze(self):
        ac = make(Alarm(True, 6, 30, DAYS_ALL), snooze=5)
        ac.update(local_s(MONDAY, 6, 30), 0)
        self.assertEqual(ac.snooze(10 * 1000), STOP)
        self.assertEqual(ac.state, SNOOZE)
        self.assertIsNone(ac.snooze(11 * 1000))
        self.assertIsNone(ac.update(local_s(MONDAY, 6, 35), 10 * 1000 + 5 * MIN_MS - 1))
        self.assertEqual(ac.update(local_s(MONDAY, 6, 35, 10), 10 * 1000 + 5 * MIN_MS), START)
        self.assertEqual((ac.state, ac.active), (RINGING, 0))

    def test_dismiss_in_snooze(self):
        ac = make(Alarm(True, 6, 30, DAYS_ALL))
        ac.update(local_s(MONDAY, 6, 30), 0)
        ac.snooze(0)
        self.assertIsNone(ac.dismiss())  # sound no longer plays
        self.assertEqual(ac.state, IDLE)
        self.assertIsNone(ac.update(local_s(MONDAY, 6, 50), 20 * MIN_MS))
        self.assertIsNone(ac.dismiss())

    def test_rings_until_finish(self):
        ac = make(Alarm(True, 6, 30, DAYS_ALL))
        ac.update(local_s(MONDAY, 6, 30), 0)
        # No time limit, rings until the sound ends
        self.assertIsNone(ac.update(local_s(MONDAY, 7, 30), 60 * MIN_MS))
        self.assertEqual(ac.state, RINGING)
        ac.finish()
        self.assertEqual(ac.state, IDLE)
        self.assertTrue(ac.alarms[0].enabled)
        self.assertIsNone(ac.update(local_s(MONDAY, 7, 31), 61 * MIN_MS))

    def test_finish_after_snooze(self):
        ac = make(Alarm(True, 6, 30, DAYS_ALL), snooze=5)
        ac.update(local_s(MONDAY, 6, 30), 0)
        ac.snooze(MIN_MS)
        ac.finish()  # does nothing in snooze
        self.assertEqual(ac.state, SNOOZE)
        self.assertEqual(ac.update(local_s(MONDAY, 6, 36), 6 * MIN_MS), START)
        ac.finish()
        self.assertEqual(ac.state, IDLE)

    def test_once_disables_after_fire(self):
        ac = make(Alarm(True, 6, 30, DAYS_ONCE), snooze=5)
        # Sunday, a one-shot alarm applies to any day
        self.assertEqual(ac.update(local_s(MONDAY + 6, 6, 30), 0), START)
        self.assertFalse(ac.alarms[0].enabled)
        self.assertTrue(ac.changed)
        # Snooze keeps working even though the alarm is already off
        ac.snooze(0)
        self.assertEqual(ac.update(local_s(MONDAY + 6, 6, 35), 5 * MIN_MS), START)
        self.assertEqual(ac.active, 0)
        ac.finish()
        # Does not ring the next day
        self.assertIsNone(ac.update(local_s(MONDAY + 7, 6, 30), 60 * MIN_MS))

    def test_second_alarm_while_ringing_is_skipped(self):
        ac = make(Alarm(True, 6, 30, DAYS_ALL), Alarm(True, 6, 31, DAYS_ALL))
        self.assertEqual(ac.update(local_s(MONDAY, 6, 30), 0), START)
        self.assertIsNone(ac.update(local_s(MONDAY, 6, 31), MIN_MS))
        self.assertEqual(ac.active, 0)
        ac.dismiss()
        self.assertIsNone(ac.update(local_s(MONDAY, 6, 31, 30), MIN_MS + 30000))

    def test_second_alarm_takes_over_snooze(self):
        ac = make(Alarm(True, 6, 30, DAYS_ALL), Alarm(True, 6, 35, DAYS_ALL))
        ac.update(local_s(MONDAY, 6, 30), 0)
        ac.snooze(0)
        self.assertEqual(ac.update(local_s(MONDAY, 6, 35), 5 * MIN_MS), START)
        self.assertEqual((ac.state, ac.active), (RINGING, 1))


if __name__ == "__main__":
    unittest.main()
