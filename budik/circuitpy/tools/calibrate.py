# Prints ADC values and button events. Hold each button in turn and read its value.
import time

from buttons import REPEAT, Buttons

PRINT_MS = 500
FULL_SCALE = 65535
VREF_MV = 3300


def now_ms():
    return time.monotonic_ns() // 1000000


def main():
    print("== Buttons, exit with Ctrl-C ==")
    buttons = Buttons()
    channels = len(buttons.values)
    low = [FULL_SCALE] * channels
    high = [0] * channels
    next_print = now_ms() + PRINT_MS
    while True:
        for event in buttons.update():
            if event[1] != REPEAT:
                print("Event:", event)
        for i, value in enumerate(buttons.values):
            low[i] = min(low[i], value)
            high[i] = max(high[i], value)
        if now_ms() >= next_print:
            next_print = now_ms() + PRINT_MS
            for i, value in enumerate(buttons.values):
                print("AB"[i], value, "min", low[i], "max", high[i],
                      "mV", value * VREF_MV // FULL_SCALE, end="   ")
                low[i] = FULL_SCALE
                high[i] = 0
            print()
        time.sleep(0.002)
