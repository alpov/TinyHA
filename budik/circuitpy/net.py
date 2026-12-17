# WiFi and NTP. update() does at most one blocking step, see ANALYZA.md 4.1 and 7.4
import time

import adafruit_ntp
import socketpool
import wifi

CONNECT_TIMEOUT_S = 5
SOCKET_TIMEOUT_S = 1  # NTP on the local network, bounds button latency
SYNC_PERIOD_MS = 3600 * 1000
# The first connect after start sometimes ends with 'No network with that ssid', hence growing delay
RETRY_FIRST_MS = 5 * 1000
RETRY_MAX_MS = 60 * 1000


def _now_ms():
    return time.monotonic_ns() // 1000000


class TimeSync:
    def __init__(self, clock, ssid, password, servers):
        self._clock = clock
        self._ssid = ssid
        self._password = password
        self._servers = tuple(servers)
        self.pool = socketpool.SocketPool(wifi.radio)  # shared with outdoor.py
        self._ntp = None
        self._next_ms = 0
        self._retry_ms = RETRY_FIRST_MS

    @property
    def connected(self):
        return wifi.radio.connected

    def update(self):
        """Returns True if it did a blocking step (connect or NTP)."""
        if _now_ms() < self._next_ms:
            return False
        if wifi.radio.connected:
            self._sync()
        else:
            self._connect()
        return True

    def _connect(self):
        print("WiFi: connecting")
        try:
            wifi.radio.connect(self._ssid, self._password, timeout=CONNECT_TIMEOUT_S)
        except (ConnectionError, OSError) as err:
            print("WiFi error:", repr(err))
            self._retry_later()
            return
        print("WiFi: IP", wifi.radio.ipv4_address)
        self._ntp = None

    def _sync(self):
        try:
            if self._ntp is None:
                self._ntp = self._new_ntp()
            self._clock.set_utc_ns(self._ntp.utc_ns)
        except (OSError, ArithmeticError) as err:
            print("NTP error:", repr(err))
            self._retry_later()
            return
        print("NTP: local time", self._clock.local())
        self._next_ms = _now_ms() + SYNC_PERIOD_MS
        self._retry_ms = RETRY_FIRST_MS

    def _retry_later(self):
        print("Next attempt in", self._retry_ms // 1000, "s")
        self._next_ms = _now_ms() + self._retry_ms
        self._retry_ms = min(self._retry_ms * 2, RETRY_MAX_MS)

    def _new_ntp(self):
        return adafruit_ntp.NTP(self.pool, server=self._servers, tz_offset=0,
                                socket_timeout=SOCKET_TIMEOUT_S)
