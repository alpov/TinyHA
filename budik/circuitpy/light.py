# Photoresistor in a divider: more light = lower ADC value. Brightness is only min or max by
# a single threshold, see ANALYZA.md 4.6.
import time

import analogio

import hw_pins

PERIOD_MS = 200
SAMPLES = 4
FILTER_SHIFT = 3  # moving average 1/8, time constant about 1.6 s

LEVEL_MIN = 1  # in the dark, level 0 is needlessly dim
LEVEL_MAX = 7  # from level 4 up the difference is small

# Pull-up 2.2 MOhm, sensor behind a red filter. Measured: 62000 still full brightness, 64000
# already minimum. Above THRESHOLD + HYSTERESIS it is dark, below THRESHOLD - HYSTERESIS light.
THRESHOLD = 63000
HYSTERESIS = 1000


def _now_ms():
    return time.monotonic_ns() // 1000000


class LightSensor:
    def __init__(self):
        self._adc = analogio.AnalogIn(hw_pins.LIGHT)
        self.value = self._read()
        self.dark = self.value > THRESHOLD
        self._next_ms = 0

    @property
    def level(self):
        """LEVEL_MIN in the dark, otherwise LEVEL_MAX."""
        return LEVEL_MIN if self.dark else LEVEL_MAX

    def _read(self):
        total = 0
        for _ in range(SAMPLES):
            total += self._adc.value
        return total // SAMPLES

    def update(self):
        now = _now_ms()
        if now < self._next_ms:
            return
        self._next_ms = now + PERIOD_MS
        self.value += (self._read() - self.value) >> FILTER_SHIFT
        if self.dark and self.value < THRESHOLD - HYSTERESIS:
            self.dark = False
        elif not self.dark and self.value > THRESHOLD + HYSTERESIS:
            self.dark = True
