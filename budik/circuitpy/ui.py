# Alarm setting with buttons, see ANALYZA.md 6. No hardware, tests in tests/test_ui.py.
# Steps: time (BACKWARD hours, FORWARD minutes), ALARM, day choice, ALARM saves.
from alarm import DAY_CHOICES

PRESS = "press"  # same as buttons.py, which cannot be imported on the PC
REPEAT = "repeat"

EDIT_TIMEOUT_MS = 30 * 1000

SAVE = "save"
CANCEL = "cancel"

STEP_TIME = "time"
STEP_DAYS = "days"


class AlarmEditor:
    def __init__(self, index, alarm, now_ms):
        self.index = index
        self.hour = alarm.hour
        self.minute = alarm.minute
        self.days = alarm.days
        self.step = STEP_TIME
        self._deadline = now_ms + EDIT_TIMEOUT_MS

    def expired(self, now_ms):
        return now_ms >= self._deadline

    def on_button(self, name, kind, now_ms):
        """Returns SAVE, CANCEL or None."""
        if kind not in (PRESS, REPEAT):
            return None
        self._deadline = now_ms + EDIT_TIMEOUT_MS
        if kind == PRESS and name == "RADIO":
            return CANCEL
        if kind == PRESS and name in ("ALARM1", "ALARM2"):
            if self.step == STEP_TIME:
                self.step = STEP_DAYS
                return None
            return SAVE
        if self.step == STEP_TIME:
            if name == "BACKWARD":
                self.hour = (self.hour + 1) % 24
            elif name == "FORWARD":
                self.minute = (self.minute + 1) % 60
        elif kind == PRESS and name in ("BACKWARD", "FORWARD"):
            shift = -1 if name == "BACKWARD" else 1
            index = (DAY_CHOICES.index(self.days) + shift) % len(DAY_CHOICES)
            self.days = DAY_CHOICES[index]
        return None

    def apply(self, alarm):
        """Saving also enables the alarm."""
        alarm.hour = self.hour
        alarm.minute = self.minute
        alarm.days = self.days
        alarm.enabled = True

    def text(self):
        """(text, colon) for Display.show()."""
        if self.step == STEP_TIME:
            return "{:2d}{:02d}".format(self.hour, self.minute), True
        return "{:4s}".format(self.days), False
