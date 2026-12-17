# Outdoor temperature from an HTTP server on the local network, see ANALYZA.md 4.7.
# Response parsing and display format without hardware, tests in tests/test_outdoor.py.
# update() does at most one blocking download via httpget.py.
import math
import re
import time

from httpget import HttpGet

TEMP_MIN = -40
TEMP_MAX = 60
RETRY_MS = 60 * 1000
DEFAULTS = {"period_s": 600, "max_age_s": 3600, "show_s": 5,
            "ring_time_s": 5, "ring_temp_s": 2}


def _now_ms():
    return time.monotonic_ns() // 1000000


def parse_temp(text, regex):
    """Temperature from regex group 1, rounded to whole degrees. None on error."""
    match = regex.search(text)
    if match is None:
        return None
    try:
        value = float(match.group(1))
    except ValueError:
        return None
    if not TEMP_MIN <= value <= TEMP_MAX:
        return None
    # Round half up, not banker's rounding: 1.5 -> 2, -0.4 -> 0
    return int(math.floor(value + 0.5))


def format_temp(value):
    """4 characters for Display.show(): " 1'C", "-5'C", "-12'", "--'C" without a value."""
    if value is None:
        return "--'C"
    if value <= -10:
        return "{:3d}'".format(value)
    return "{:2d}'C".format(value)


class OutdoorTemp:
    def __init__(self, config, pool):
        """config: 'outdoor' dict from config.json. Bad url or regex = ValueError."""
        settings = dict(DEFAULTS)
        settings.update(config)
        self._http = HttpGet(pool, settings["url"], settings.get("host"))
        self._regex = re.compile(settings["regex"])
        self._period_ms = int(settings["period_s"] * 1000)
        self._max_age_ms = int(settings["max_age_s"] * 1000)
        self.show_ms = int(settings["show_s"] * 1000)
        self.ring_time_ms = int(settings["ring_time_s"] * 1000)
        self.ring_temp_ms = int(settings["ring_temp_s"] * 1000)
        self._value = None
        self._value_ms = None
        self._next_ms = 0

    def update(self, now=None):
        """Downloads the temperature when due. Returns True if a download blocked."""
        if now is None:
            now = _now_ms()
        if now < self._next_ms:
            return False
        try:
            value = parse_temp(self._http.get(), self._regex)
        except (OSError, ValueError) as err:
            print("Temperature error:", repr(err))
            self._next_ms = now + RETRY_MS
            return True
        if value is None:
            print("Temperature: no valid value in the response")
            self._next_ms = now + RETRY_MS
            return True
        if value != self._value:
            print("Temperature:", value)
        self._value = value
        self._value_ms = now
        self._next_ms = now + self._period_ms
        return True

    def value(self, now):
        """Last temperature, None if missing or older than max_age_s."""
        if self._value_ms is None or now - self._value_ms > self._max_age_ms:
            return None
        return self._value

    def text(self, now):
        return format_temp(self.value(now))
