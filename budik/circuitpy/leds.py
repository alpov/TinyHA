# Indicators ALARM 1, ALARM 2 and BAT (temperature on display) with PWM brightness.
# Call update() from the loop.
import time

import pwmio

import hw_pins

OFF = 0
ON = 1
BLINK = 2  # 1 Hz
BLINK_FAST = 3  # 4 Hz

PWM_HZ = 1000
_PERIOD_MS = {BLINK: 1000, BLINK_FAST: 250}

# Duty cycle for brightness level 0-7, same levels as the display. level None = off.
# Only levels 1 (dark) and 7 are used, level 1 = 6500 by trial.
DUTY = (2400, 6500, 9000, 9600, 19200, 32000, 48000, 65535)


def _now_ms():
    return time.monotonic_ns() // 1000000


class Leds:
    def __init__(self, level=7):
        self._pwm = tuple(
            pwmio.PWMOut(pin, frequency=PWM_HZ, duty_cycle=0)
            for pin in (hw_pins.LED1, hw_pins.LED2, hw_pins.LED_BAT)
        )
        self._modes = [OFF, OFF, OFF]
        self._duty = [0, 0, 0]
        self.level = level

    def set_mode(self, index, mode):
        """index 0 = ALARM 1, 1 = ALARM 2, 2 = BAT."""
        self._modes[index] = mode

    def update(self):
        now = _now_ms()
        for i, pwm in enumerate(self._pwm):
            lit = self.level is not None and self._is_lit(self._modes[i], now)
            duty = DUTY[self.level] if lit else 0
            if duty != self._duty[i]:
                pwm.duty_cycle = duty
                self._duty[i] = duty

    @staticmethod
    def _is_lit(mode, now):
        if mode in (OFF, ON):
            return mode == ON
        period = _PERIOD_MS[mode]
        return now % period < period // 2
