# M0: check of firmware, modules, free space and SMPS_MODE. Writes nothing.
import gc
import os

import board
import digitalio
import microcontroller

MODULES = (
    "audiobusio", "audiocore", "audiomixer", "audiomp3", "analogio",
    "digitalio", "pwmio", "wifi", "socketpool", "rtc", "supervisor",
    "microcontroller", "nvm", "watchdog",
)
LIBRARIES = ("tm1637_display", "adafruit_ntp")


def check_imports(names, label):
    missing = []
    for name in names:
        try:
            __import__(name)
        except ImportError:
            missing.append(name)
    print(label, "OK" if not missing else "MISSING: " + ", ".join(missing))


def check_smps():
    try:
        pin = digitalio.DigitalInOut(board.SMPS_MODE)
        pin.switch_to_output(True)
        print("SMPS_MODE PWM:", pin.value)
        pin.deinit()
    except Exception as err:
        print("SMPS_MODE ERROR:", repr(err))


def main():
    print("== M0 ==")
    print("Firmware:", os.uname().version)
    print("Board:", os.uname().machine)
    print("CPU Hz:", microcontroller.cpu.frequency)

    check_imports(MODULES, "Modules:")
    check_imports(LIBRARIES, "Libraries:")

    fs = os.statvfs("/")
    print("CIRCUITPY kB: total", fs[0] * fs[2] // 1024, "free", fs[0] * fs[3] // 1024)

    gc.collect()
    print("RAM free kB:", gc.mem_free() // 1024)
    print("NVM bytes:", len(microcontroller.nvm))
    check_smps()
    print("== end ==")
