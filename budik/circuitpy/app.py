# Alarm clock main loop, buttons per ANALYZA.md 6. Alarms and volume in NVM.
import json
import time

import buttons as btn
import leds as leds_module
from alarm import (RINGING, START, STOP, Alarm, AlarmClock, DAYS_WEEKEND, DAYS_WORK,
                   next_alarm)
from audio import Audio
from buttons import Buttons
from clock_tz import Clock
from display import Display
from leds import Leds
from light import LEVEL_MAX, LightSensor
from net import TimeSync
from outdoor import OutdoorTemp
from remote import Remote
from state_nvm import Store
from ui import CANCEL, SAVE, AlarmEditor

CONFIG_PATH = "/config.json"
ALARM_PATHS = ("/alarm1.mp3", "/alarm2.mp3")
DEFAULTS = {"snooze_min": 5, "ramp_s": 10}
DEFAULT_VOLUME = 50
SYNC_STALE_S = 24 * 3600
LOOP_SLEEP_S = 0.01
# Longest blocking step is WiFi connect 5 s or NTP 1 s, RP2350 maximum is 8 s
WATCHDOG_S = 8

MODE_CLOCK = "clock"
MODE_EDIT = "edit"
MODE_PLAY = "play"

OVERLAY_MS = 3000  # next alarm, sync age
LED_TEMP = 2  # index of the BAT indicator in leds.py
VOLUME_STEP = 10
VOLUME_MIN = 10
SAVE_DELAY_MS = 5000  # after the last change of volume or alarm on/off


def now_ms():
    return time.monotonic_ns() // 1000000


def load_config():
    config = dict(DEFAULTS)
    try:
        with open(CONFIG_PATH) as file:
            config.update(json.load(file))
    except (OSError, ValueError) as err:
        print("config.json:", repr(err))
    return config


class App:
    def __init__(self, config=None, nvm=None):
        """nvm: object instead of microcontroller.nvm, for tests without flash writes."""
        self.config = load_config() if config is None else config
        # Audio first: the decoder needs contiguous memory
        self.audio = Audio(DEFAULT_VOLUME)
        self.display = Display()
        self.leds = Leds()
        self.light = LightSensor()
        self.buttons = Buttons()
        self.clock = Clock()
        self.sync = None
        if "wifi_ssid" in self.config:
            self.sync = TimeSync(self.clock, self.config["wifi_ssid"],
                                 self.config["wifi_password"], self.config["ntp_servers"])
        else:
            print("config.json without WiFi, no time")
        self.outdoor = None
        if self.sync is not None and "outdoor" in self.config:
            try:
                self.outdoor = OutdoorTemp(self.config["outdoor"], self.sync.pool)
            except (KeyError, ValueError) as err:
                print("config.json outdoor:", repr(err))
        self.remote = None
        if self.sync is not None and "remote" in self.config:
            try:
                self.remote = Remote(self.config["remote"], self.sync.pool)
            except ValueError as err:
                print("config.json remote:", repr(err))

        self.store = Store(nvm)
        state = self.store.load()
        if state is None:
            print("NVM invalid, defaults")
            alarms = [Alarm(hour=6, minute=30, days=DAYS_WORK),
                      Alarm(hour=8, minute=0, days=DAYS_WEEKEND)]
        else:
            alarms, self.audio.volume = state
            print("NVM:", alarms, "volume", self.audio.volume)
        self.alarm_clock = AlarmClock(alarms, self.config["snooze_min"])

        self.mode = MODE_CLOCK
        self.editor = None
        self._play_index = 0  # test playback: track of alarm 1 or 2
        self._overlay = None  # (text, colon, until, indicator index or None)
        self._temp_until = None  # SNOOZE at rest: temperature until this time
        self._ring_ms = 0  # ringing start, time and temperature alternate from it
        self._save_at = None
        # Button that ended ringing or editing: its SHORT/LONG on release is ignored
        self._swallow = set()

    @property
    def alarms(self):
        return self.alarm_clock.alarms

    def step(self):
        now = now_ms()
        for name, kind in self.buttons.update():
            self._on_button(name, kind, now)
        if self.mode == MODE_EDIT and self.editor.expired(now):
            print("Setting cancelled, 30 s without a press")
            self._end_mode()
        # Network blocks up to several seconds: not while ringing, snoozing, editing or playing.
        # At most one blocking action per step: remote action, else WiFi/NTP, else temperature.
        if self.sync is not None and not self.alarm_clock.busy and self.mode == MODE_CLOCK:
            if self.remote is not None and self.remote.pending:
                self.remote.run(self.sync.connected)
            elif (not self.sync.update() and self.outdoor is not None
                    and self.sync.connected):
                self.outdoor.update()

        action = self.alarm_clock.update(self.clock.local_s(), now_ms())
        if action == START and self.mode != MODE_CLOCK:
            print("Alarm interrupted", self.mode)
            self._end_mode()  # audio.start() takes over the sound
        self._apply(action)
        if self.alarm_clock.changed:
            # One-shot alarm turned off, saved after ringing
            self.alarm_clock.changed = False
            self._mark_dirty(now)

        self.audio.update()
        if self.audio.finished:
            # Track played to the end: end of ringing or of test playback
            self.audio.finished = False
            if self.alarm_clock.state == RINGING:
                self.alarm_clock.finish()
            elif self.mode == MODE_PLAY:
                self._next_track()
        self.light.update()
        self._save_if_due(now)
        self._show(now)
        self.leds.update()

    def run(self, watchdog=True):
        """Main loop. The watchdog resets the board if the loop hangs."""
        wdt = None
        if watchdog:
            import microcontroller
            from watchdog import WatchDogMode
            wdt = microcontroller.watchdog
            wdt.timeout = WATCHDOG_S
            wdt.mode = WatchDogMode.RESET
        try:
            while True:
                if wdt is not None:
                    wdt.feed()
                self.step()
                time.sleep(LOOP_SLEEP_S)
        except KeyboardInterrupt:
            # In the REPL the watchdog would reset the board after 8 s
            if wdt is not None:
                wdt.mode = None
            raise

    # Sound and saving

    def _apply(self, action):
        if action == START:
            self._ring_ms = now_ms()
            self._temp_until = None
            self.audio.start(ALARM_PATHS[self.alarm_clock.active], self.config["ramp_s"])
        elif action == STOP:
            self.audio.stop()

    def _mark_dirty(self, now, delay_ms=SAVE_DELAY_MS):
        self._save_at = now + delay_ms

    def _save_if_due(self, now):
        # Never while ringing, see ANALYZA.md 5
        if self._save_at is None or now < self._save_at or self.alarm_clock.busy:
            return
        self._save_at = None
        if self.store.save(self.alarms, self.audio.volume):
            print("NVM saved")

    # Buttons

    def _on_button(self, name, kind, now):
        if name in self._swallow and kind != btn.PRESS:
            if kind in (btn.SHORT, btn.LONG):
                self._swallow.discard(name)
            return
        if self.alarm_clock.busy:
            self._on_button_ringing(name, kind, now)
        elif self.mode == MODE_EDIT:
            self._on_button_edit(name, kind, now)
        elif self.mode == MODE_PLAY:
            self._on_button_play(name, kind, now)
        else:
            self._on_button_clock(name, kind, now)

    def _on_button_ringing(self, name, kind, now):
        if kind != btn.PRESS:
            return
        if name == "SNOOZE":
            self._apply(self.alarm_clock.snooze(now))
            self._swallow.add(name)
        elif name in ("ALARM1", "ALARM2"):
            self._apply(self.alarm_clock.dismiss())
            self._swallow.add(name)

    def _on_button_edit(self, name, kind, now):
        result = self.editor.on_button(name, kind, now)
        if result is not None:
            # Otherwise SHORT on release of the confirming ALARM would toggle the alarm at once
            self._swallow.add(name)
        if result == SAVE:
            alarm = self.alarms[self.editor.index]
            self.editor.apply(alarm)
            print("Set", self.editor.index + 1, alarm)
            self._end_mode()
            self._mark_dirty(now, 0)
        elif result == CANCEL:
            print("Setting cancelled")
            self._end_mode()

    def _on_button_play(self, name, kind, now):
        if kind == btn.PRESS and name == "RADIO":
            self._next_track()
        elif kind in (btn.PRESS, btn.REPEAT) and name in ("ALARM1", "ALARM2"):
            step = -VOLUME_STEP if name == "ALARM1" else VOLUME_STEP
            self.audio.volume = max(VOLUME_MIN, self.audio.volume + step)
            print("Volume", self.audio.volume)

    def _on_button_clock(self, name, kind, now):
        if name in ("ALARM1", "ALARM2"):
            index = 0 if name == "ALARM1" else 1
            alarm = self.alarms[index]
            if kind == btn.SHORT:
                alarm.enabled = not alarm.enabled
                print(name, alarm)
                if alarm.enabled:
                    self._show_alarm(index, now)
                self._mark_dirty(now)
            elif kind == btn.LONG:
                print(name, "setting")
                self.editor = AlarmEditor(index, alarm, now)
                self.mode = MODE_EDIT
                self._overlay = None
                self._temp_until = None
        elif name == "SNOOZE" and kind == btn.SHORT and self.outdoor is not None:
            # Temperature for show_s, another press returns the time at once
            if self._temp_until is None:
                self._overlay = None
                self._temp_until = now + self.outdoor.show_ms
            else:
                self._temp_until = None
        elif self.remote is not None and self.remote.request(name, kind, now):
            # Sent by the network step later in this same loop pass
            self._temp_until = None
        elif name == "RADIO" and kind == btn.PRESS:
            print("Test playback, volume", self.audio.volume)
            self.mode = MODE_PLAY
            self._overlay = None
            self._temp_until = None
            self._play_track(0)
        elif name == "MEM" and kind == btn.SHORT:
            found = next_alarm(self.alarms, self.clock.local_s())
            if found is None:
                self._set_overlay("----", False, now)
            else:
                self._show_alarm(found[0], now)
        elif name == "MEM" and kind == btn.LONG:
            if self.clock.valid:
                age = self.clock.sync_age_s
                hours = min(99, age // 3600)
                self._set_overlay("{:2d}{:02d}".format(hours, age // 60 % 60), True, now)
            else:
                self._set_overlay("----", False, now)

    # Modes and display

    def _end_mode(self):
        if self.mode == MODE_PLAY:
            self.audio.stop()
        self.mode = MODE_CLOCK
        self.editor = None

    def _play_track(self, index):
        print("Playback", ALARM_PATHS[index])
        self._play_index = index
        self.audio.start(ALARM_PATHS[index], self.config["ramp_s"])

    def _next_track(self):
        """RADIO or end of track: track 1, then 2, then stop."""
        if self._play_index + 1 < len(ALARM_PATHS):
            self._play_track(self._play_index + 1)
        else:
            self._stop_play()

    def _stop_play(self):
        print("Playback ended")
        self._end_mode()
        self._mark_dirty(now_ms())

    def _set_overlay(self, text, colon, now, led=None):
        self._overlay = (text, colon, now + OVERLAY_MS, led)
        self._temp_until = None

    def _show_alarm(self, index, now):
        alarm = self.alarms[index]
        self._set_overlay("{:2d}{:02d}".format(alarm.hour, alarm.minute), True, now, index)

    def _colon(self):
        # Indicators show enabled alarms, the colon only reports the time state
        stale = self.clock.valid and self.clock.sync_age_s > SYNC_STALE_S
        period = 500 if stale else 1000
        return now_ms() % period < period // 2

    def _ring_shows_temp(self, now):
        """Ringing and snooze: ring_time_s of time, then ring_temp_s of temperature."""
        if (self.outdoor is None or not self.alarm_clock.busy
                or self.outdoor.value(now) is None):
            return False
        period = self.outdoor.ring_time_ms + self.outdoor.ring_temp_ms
        return (now - self._ring_ms) % period >= self.outdoor.ring_time_ms

    def _show(self, now):
        if self._overlay is not None and now >= self._overlay[2]:
            self._overlay = None
        if self._temp_until is not None and now >= self._temp_until:
            self._temp_until = None
        # Always full brightness while ringing, otherwise by ambient light
        busy = self.alarm_clock.busy
        ringing = self.alarm_clock.state == RINGING
        level = LEVEL_MAX if ringing else self.light.level
        self.display.level = level
        self.leds.level = level

        showing_temp = False
        if self.mode == MODE_EDIT:
            self.display.show(*self.editor.text())
        elif self.mode == MODE_PLAY:
            self.display.show("{:4d}".format(self.audio.volume))
        elif self._overlay is not None:
            self.display.show(self._overlay[0], self._overlay[1])
        elif self._temp_until is not None or self._ring_shows_temp(now):
            self.display.show(self.outdoor.text(now))
            showing_temp = True
        else:
            local = self.clock.local()
            if local is None:
                self.display.show_no_time(self._colon())
            else:
                self.display.show_time(local[3], local[4], self._colon())

        for index, alarm in enumerate(self.alarms):
            if busy and index == self.alarm_clock.active:
                mode = leds_module.BLINK_FAST if ringing else leds_module.BLINK
            elif self.mode == MODE_EDIT and index == self.editor.index:
                mode = leds_module.BLINK_FAST
            elif self._overlay is not None and self._overlay[3] == index:
                mode = leds_module.BLINK_FAST
            else:
                mode = leds_module.ON if alarm.enabled else leds_module.OFF
            self.leds.set_mode(index, mode)
        # BAT indicator marks the temperature on the display
        self.leds.set_mode(LED_TEMP, leds_module.ON if showing_temp else leds_module.OFF)


def main():
    print("== Alarm clock ==")
    App().run()
