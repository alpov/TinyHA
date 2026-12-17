# Buttons on two resistor ladders. Call update() from the loop, returns events.
import time

import analogio

import hw_pins

SCAN_MS = 10
SAMPLES = 4
# Debounce counted in scans, not ms: the app loop scans only once per ~12 ms,
# 30 ms required 4 scans and a short tap (under ~40 ms) was lost.
# 2 equal scans in a row also reject an average caught on a transition edge.
STABLE_SCANS = 2
LONG_MS = 1000

PRESS = "press"  # right after press
SHORT = "short"  # released before a long press
LONG = "long"  # held LONG_MS
REPEAT = "repeat"  # repeat while held, for fast setting

REPEAT_DELAY_MS = 500
REPEAT_MS = 250
REPEAT_FAST_AFTER_MS = 2500
REPEAT_FAST_MS = 80

# ADC values measured with tools/calibrate.py. Buttons in a ladder are in parallel, each
# with its own resistor to ground. A value outside the windows (two buttons at once) = no button,
# a press with a short (SNOOZE, MEM) overrides the others in the branch.
TOLERANCE = 1500
LADDER_A = (("SNOOZE", 180), ("BACKWARD", 24900), ("FORWARD", 39450), ("RADIO", 47940))
LADDER_B = (("MEM", 180), ("ALARM1", 24960), ("ALARM2", 39460))

NO_EVENTS = ()


def _now_ms():
    return time.monotonic_ns() // 1000000


class _Ladder:
    def __init__(self, pin, limits):
        self._adc = analogio.AnalogIn(pin)
        self._limits = limits
        self._candidate = None
        self._stable = 0
        self._button = None
        self._pressed_at = 0
        self._long_sent = False
        self._next_repeat = 0
        self.value = 0

    def _classify(self):
        for name, nominal in self._limits:
            if abs(self.value - nominal) <= TOLERANCE:
                return name
        return None

    def scan(self, now, events):
        total = 0
        for _ in range(SAMPLES):
            total += self._adc.value
        self.value = total // SAMPLES

        name = self._classify()
        if name == self._candidate:
            self._stable += 1
        else:
            self._candidate = name
            self._stable = 1
        if name != self._button and self._stable >= STABLE_SCANS:
            self._change(name, now, events)
        if self._button is not None and not self._long_sent and now - self._pressed_at >= LONG_MS:
            self._long_sent = True
            events.append((self._button, LONG))
        if self._button is not None and now >= self._next_repeat:
            held = now - self._pressed_at
            self._next_repeat = now + (REPEAT_FAST_MS if held >= REPEAT_FAST_AFTER_MS else REPEAT_MS)
            events.append((self._button, REPEAT))

    def _change(self, name, now, events):
        if self._button is not None and not self._long_sent:
            events.append((self._button, SHORT))
        self._button = name
        self._pressed_at = now
        self._long_sent = False
        self._next_repeat = now + REPEAT_DELAY_MS
        if name is not None:
            events.append((name, PRESS))


class Buttons:
    def __init__(self):
        self._ladders = (_Ladder(hw_pins.BTN_A, LADDER_A), _Ladder(hw_pins.BTN_B, LADDER_B))
        self._next_scan = 0

    @property
    def values(self):
        """Last ADC averages, for calibration."""
        return tuple(ladder.value for ladder in self._ladders)

    def update(self):
        now = _now_ms()
        if now < self._next_scan:
            return NO_EVENTS
        self._next_scan = now + SCAN_MS
        events = []
        for ladder in self._ladders:
            ladder.scan(now, events)
        return events
