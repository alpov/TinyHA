# Alarms: when to ring and snooze, see ANALYZA.md 4.1 and 4.2. No hardware, PC tests
# in tests/test_alarm.py. Alarm time is local time in seconds, snooze runs on
# monotonic ms so a time sync cannot shift it. Ringing ends with finish() when the sound ends.
from clock_tz import SECONDS_PER_DAY, weekday

DAYS_WORK = "1-5"
DAYS_WEEKEND = "6-7"
DAYS_ALL = "1-7"
DAYS_ONCE = "OncE"  # nearest day, the alarm turns itself off after ringing
# The order is also the NVM index, add new choices only at the end
DAY_CHOICES = (DAYS_WORK, DAYS_WEEKEND, DAYS_ALL, DAYS_ONCE)

# The alarm rings even if a time sync skips its minute, at most this many minutes late
FIRE_WINDOW_MIN = 2
MINUTES_PER_DAY = 1440

IDLE = "idle"
RINGING = "ringing"
SNOOZE = "snooze"

# Sound actions, returned by update(), snooze() and dismiss()
START = "start"
STOP = "stop"


class Alarm:
    def __init__(self, enabled=False, hour=7, minute=0, days=DAYS_WORK):
        self.enabled = enabled
        self.hour = hour
        self.minute = minute
        self.days = days

    def on_day(self, day_of_week):
        """day_of_week 1 = Monday, 7 = Sunday."""
        if self.days == DAYS_WORK:
            return day_of_week <= 5
        if self.days == DAYS_WEEKEND:
            return day_of_week >= 6
        return True

    def __repr__(self):
        return "Alarm({}, {}:{:02d}, {})".format(
            "on" if self.enabled else "off", self.hour, self.minute, self.days)


class AlarmClock:
    def __init__(self, alarms, snooze_min):
        self.alarms = alarms
        self.state = IDLE
        self.active = None  # index of the alarm that is ringing or waiting in snooze
        self._snooze_ms = snooze_min * 60 * 1000
        self._until_ms = 0
        # A one-shot alarm turned off: the app should save the settings
        self.changed = False
        # Last ringing day of each alarm: a time jump backwards does not trigger it twice
        self._fired_day = [None] * len(alarms)

    @property
    def busy(self):
        return self.state != IDLE

    def update(self, local_s, now_ms):
        """local_s None = time unknown, no ringing. Returns START, STOP or None."""
        due = self._due(local_s)
        if due is not None:
            index, day = due
            self._fired_day[index] = day
            alarm = self.alarms[index]
            if alarm.days == DAYS_ONCE:
                # Turns off right away, snooze and playback continue via self.active
                alarm.enabled = False
                self.changed = True
            # While ringing another alarm is only marked done, after snooze it takes over
            if self.state != RINGING:
                self._ring(index, now_ms)
                return START
        if self.state == SNOOZE and now_ms >= self._until_ms:
            self._ring(self.active, now_ms)
            return START
        return None

    def snooze(self, now_ms):
        if self.state != RINGING:
            return None
        print("Alarm", self.active + 1, "snooze")
        self.state = SNOOZE
        self._until_ms = now_ms + self._snooze_ms
        return STOP

    def finish(self):
        """Sound finished on its own. The alarm stays on for the next day."""
        if self.state == RINGING:
            print("Alarm", self.active + 1, "finished")
            self._idle()

    def dismiss(self):
        """Stops ringing and snooze. The alarm stays on for the next day."""
        if self.state == IDLE:
            return None
        print("Alarm", self.active + 1, "off")
        was_ringing = self.state == RINGING
        self._idle()
        return STOP if was_ringing else None

    def _ring(self, index, now_ms):
        print("Alarm", index + 1, "ringing")
        self.state = RINGING
        self.active = index

    def _idle(self):
        self.state = IDLE
        self.active = None

    def _due(self, local_s):
        if local_s is None:
            return None
        now_min = local_s // 60
        today = local_s // SECONDS_PER_DAY
        for index, alarm in enumerate(self.alarms):
            if not alarm.enabled:
                continue
            # Yesterday, for the window across midnight
            for day in (today, today - 1):
                start = day * MINUTES_PER_DAY + alarm.hour * 60 + alarm.minute
                if (start <= now_min < start + FIRE_WINDOW_MIN
                        and self._fired_day[index] != day
                        and alarm.on_day(weekday(day))):
                    return index, day
        return None


def next_alarm(alarms, local_s):
    """Nearest enabled alarm after the current minute: (index, local time in s), else None."""
    if local_s is None:
        return None
    now_min = local_s // 60
    today = local_s // SECONDS_PER_DAY
    best = None
    for day in range(today, today + 8):
        for index, alarm in enumerate(alarms):
            start = day * MINUTES_PER_DAY + alarm.hour * 60 + alarm.minute
            if (alarm.enabled and start > now_min and alarm.on_day(weekday(day))
                    and (best is None or start < best[1])):
                best = (index, start)
        if best is not None:
            return best[0], best[1] * 60
    return None
