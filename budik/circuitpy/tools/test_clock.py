# M4: WiFi, NTP and time display. Without config.json the display stays at ----.
import json
import time

from clock_tz import Clock
from display import Display
from net import TimeSync

CONFIG_PATH = "/config.json"
SYNC_STALE_S = 24 * 3600


def now_ms():
    return time.monotonic_ns() // 1000000


def load_config():
    try:
        with open(CONFIG_PATH) as file:
            return json.load(file)
    except (OSError, ValueError) as err:
        print("config.json:", repr(err))
        return None


def colon_state(clock):
    period = 500 if clock.valid and clock.sync_age_s > SYNC_STALE_S else 1000
    return now_ms() % period < period // 2


def main():
    print("== M4 time, exit with Ctrl-C ==")
    display = Display()
    clock = Clock()
    config = load_config()
    sync = None
    if config is not None:
        sync = TimeSync(clock, config["wifi_ssid"], config["wifi_password"], config["ntp_servers"])

    shown_minute = None
    while True:
        if sync is not None:
            sync.update()
        local = clock.local()
        if local is None:
            display.show_no_time(colon_state(clock))
        else:
            display.show_time(local[3], local[4], colon_state(clock))
            if local[4] != shown_minute:
                shown_minute = local[4]
                print("Time:", local)
        time.sleep(0.02)
