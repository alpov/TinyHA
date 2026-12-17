# Outdoor temperature: WiFi, several downloads per config.json, duration and memory. Display and
# LED BAT show the result. The period from config.json is ignored in the test.
import gc
import json
import time

import leds as leds_module
from clock_tz import Clock
from display import Display
from leds import Leds
from net import TimeSync
from outdoor import OutdoorTemp

ROUNDS = 5
PAUSE_S = 3
# Artificial time one hour apart so every round downloads regardless of period_s
ROUND_MS = 3600 * 1000


def main():
    print("== Outdoor temperature, exit with Ctrl-C ==")
    with open("/config.json") as file:
        config = json.load(file)
    display = Display()
    leds = Leds()
    leds.set_mode(2, leds_module.ON)
    sync = TimeSync(Clock(), config["wifi_ssid"], config["wifi_password"],
                    config["ntp_servers"])
    while not sync.connected:
        sync.update()
        time.sleep(0.5)
    outdoor = OutdoorTemp(config["outdoor"], sync.pool)
    for round_no in range(1, ROUNDS + 1):
        gc.collect()
        free = gc.mem_free()
        start = time.monotonic_ns()
        now = ROUND_MS * round_no
        outdoor.update(now)
        took_ms = (time.monotonic_ns() - start) // 1000000
        print("Round", round_no, "temperature", outdoor.value(now), "display", outdoor.text(now),
              "took ms", took_ms, "RAM kB", free // 1024, "->", gc.mem_free() // 1024)
        display.show(outdoor.text(now))
        leds.update()
        time.sleep(PAUSE_S)
