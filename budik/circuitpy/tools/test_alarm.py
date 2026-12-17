# M5: live alarm with shortened snooze. After sync sets alarm 1 to the next minute
# and alarm 2 3 minutes later, both on all days. Missing MP3 = fallback tone.
# NVM is not used, button settings are dropped after the test.
import gc
import time

from alarm import DAYS_ALL
from app import App, load_config
from state_nvm import SIZE

SNOOZE_MIN = 1
RAMP_S = 5
ALARM2_AFTER_MIN = 3


def main():
    print("== M5 alarm, exit with Ctrl-C ==")
    config = load_config()
    config.update(snooze_min=SNOOZE_MIN, ramp_s=RAMP_S)
    # Test alarms are not saved, NVM only in RAM
    app = App(config, nvm=bytearray(SIZE))
    gc.collect()
    print("RAM free kB:", gc.mem_free() // 1024)
    print("Snooze", SNOOZE_MIN, "min, ramp", RAMP_S, "s, ringing until the track ends")

    armed = False
    last = None
    worst_ms = 0
    while True:
        start = time.monotonic_ns()
        app.step()
        worst_ms = max(worst_ms, (time.monotonic_ns() - start) // 1000000)
        if not armed and app.clock.valid:
            armed = True
            local = app.clock.local()
            minute = local[3] * 60 + local[4] + 1
            for index, offset in enumerate((0, ALARM2_AFTER_MIN)):
                alarm = app.alarms[index]
                total = (minute + offset) % 1440
                alarm.hour, alarm.minute, alarm.days = total // 60, total % 60, DAYS_ALL
                alarm.enabled = True
                print("Set", index + 1, alarm)
        state = (app.alarm_clock.state, app.alarm_clock.active, app.audio.playing)
        if state != last:
            last = state
            gc.collect()
            print("State:", state, "time", app.clock.local(), "loop max ms", worst_ms,
                  "RAM kB", gc.mem_free() // 1024)
            worst_ms = 0
        time.sleep(0.01)
