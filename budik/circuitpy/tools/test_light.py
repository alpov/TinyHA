# Photoresistor and indicators: prints value and level, display and LEDs follow the level.
import time

import leds as leds_module
from display import Display
from leds import Leds
from light import LightSensor

PRINT_MS = 500
MODE_MS = 3000
MODES = (leds_module.ON, leds_module.BLINK, leds_module.BLINK_FAST, leds_module.OFF)
MODE_NAMES = ("on", "blink 1 Hz", "blink 4 Hz", "off")


def now_ms():
    return time.monotonic_ns() // 1000000


def main():
    print("== Photoresistor and LEDs, exit with Ctrl-C ==")
    display = Display()
    leds = Leds()
    light = LightSensor()
    next_print = 0
    next_mode = 0
    mode = 0
    while True:
        light.update()
        display.level = light.level
        leds.level = light.level
        display.show("   {}".format(light.level))
        leds.update()
        now = now_ms()
        if now >= next_mode:
            next_mode = now + MODE_MS
            print("LED:", MODE_NAMES[mode])
            leds.set_mode(0, MODES[mode])
            leds.set_mode(1, MODES[(mode + 1) % len(MODES)])
            mode = (mode + 1) % len(MODES)
        if now >= next_print:
            next_print = now + PRINT_MS
            print("Light:", light.value, "level:", light.level)
        time.sleep(0.01)
