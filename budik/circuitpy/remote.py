# Remote actions: an HTTP GET on a short or long press of minus/plus at rest (e.g. blinds),
# see ANALYZA.md 4.8. A press only queues the request, run() sends it from the network step
# later in the same loop pass, so the blocking download never runs inside button handling.
import time

from httpget import HttpGet

# Config key -> (button, event kind). Events as in buttons.py, which cannot be imported on the PC
KEYS = {
    "minus_short": ("BACKWARD", "short"),
    "minus_long": ("BACKWARD", "long"),
    "plus_short": ("FORWARD", "short"),
    "plus_long": ("FORWARD", "long"),
}
MAX_WAIT_MS = 5000  # a request not sent by then (ringing, no WiFi) is dropped


def _now_ms():
    return time.monotonic_ns() // 1000000


class Remote:
    def __init__(self, config, pool):
        """config: 'remote' dict from config.json. Missing keys = no action. Bad url = ValueError."""
        host = config.get("host")
        self._actions = {}
        for key, event in KEYS.items():
            if config.get(key):
                self._actions[event] = (key, HttpGet(pool, config[key], host))
        self._pending = None
        self._pending_ms = 0

    def handles(self, name, kind):
        return (name, kind) in self._actions

    def request(self, name, kind, now=None):
        """Queues the action for the button event. Returns True if there is one."""
        action = self._actions.get((name, kind))
        if action is None:
            return False
        self._pending = action
        self._pending_ms = _now_ms() if now is None else now
        return True

    @property
    def pending(self):
        return self._pending is not None

    def run(self, connected, now=None):
        """Sends the queued request, the response is not checked. False when not sent."""
        if now is None:
            now = _now_ms()
        key, http = self._pending
        self._pending = None
        if now - self._pending_ms > MAX_WAIT_MS:
            print("Remote", key, "dropped, waited too long")
            return False
        if not connected:
            print("Remote", key, "no WiFi")
            return False
        try:
            http.send()
        except OSError as err:
            print("Remote", key, "error:", repr(err))
            return False
        print("Remote", key, "sent")
        return True
