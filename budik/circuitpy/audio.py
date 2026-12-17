# MP3 playback with a fallback tone. Volume changes without blocking, call update() from the loop.
# MP3 plays once to the end, then finished = True. The fallback tone plays TONE_PLAY_MS.
import array
import math
import time

import audiobusio
import audiocore
import audiomixer
import audiomp3

import hw_pins

LEVEL_MAX = 0.4  # 100 % volume, see ANALYZA.md 4.3
MP3_BUFFER_SIZE = 16 * 1024
MIXER_BUFFER_SIZE = 4096
FADE_OUT_S = 0.5
# Ramp linear in dB from -40 dB: even to the ear, a linear amplitude ramp jumps up at once
FADE_IN_DB = 40
_FADE_FLOOR = 10 ** (-FADE_IN_DB / 20)

TONE_RATE = 32000
TONE_HZ = 1000
TONE_AMPLITUDE = 30000
TONE_PLAY_MS = 60 * 1000

MIN_PLAY_MS = 2000  # MP3 ending sooner is taken as a file error and the tone plays
DRAIN_MS = 200  # after MP3 end wait for the mixer buffer to drain so the end is not cut


def _now_ms():
    # Float from time.monotonic() loses precision after a long run
    return time.monotonic_ns() // 1000000


def _fade_in_shape(progress):
    """0 to 1, exponential in amplitude, i.e. linear in dB."""
    gain = 10 ** (FADE_IN_DB * (progress - 1) / 20)
    return (gain - _FADE_FLOOR) / (1 - _FADE_FLOOR)


def _make_tone():
    period = TONE_RATE // TONE_HZ
    buffer = array.array("h", (0 for _ in range(period)))
    for i in range(period):
        buffer[i] = int(TONE_AMPLITUDE * math.sin(2 * math.pi * i / period))
    return audiocore.RawSample(buffer, channel_count=1, sample_rate=TONE_RATE)


class Audio:
    def __init__(self, volume=100):
        # The decoder needs contiguous memory, so allocate right after start
        self._mp3_buffer = bytearray(MP3_BUFFER_SIZE)
        self._tone = _make_tone()
        self._i2s = audiobusio.I2SOut(hw_pins.I2S_BCLK, hw_pins.I2S_LRCLK, hw_pins.I2S_DIN)
        self._decoder = None
        self._mixer = None
        self._voice = None
        self._stopping = False
        self._volume = volume
        self._level = 0.0
        self._ramp_from = 0.0
        self._ramp_to = 0.0
        self._ramp_start = 0
        self._ramp_ms = 1
        self._started_ms = 0
        self._ended_ms = None
        self._tone_until = None
        self._finish_on_stop = False
        self.finished = False  # track or tone ended on their own, not via stop()

    @property
    def playing(self):
        return self._voice is not None

    @property
    def volume(self):
        return self._volume

    @volume.setter
    def volume(self, percent):
        self._volume = max(0, min(100, percent))
        if self.playing and not self._stopping:
            self._ramp_to = self._target_level()

    def start(self, path, ramp_s):
        """Plays the MP3 once to the end, fallback tone on error."""
        self._release()
        self.finished = False
        self._finish_on_stop = False
        self._started_ms = _now_ms()
        try:
            self._decoder = audiomp3.MP3Decoder(path, self._mp3_buffer)
            self._open_voice(self._decoder.sample_rate, self._decoder.channel_count)
            self._voice.play(self._decoder, loop=False)
        except (OSError, ValueError, RuntimeError) as err:
            print("MP3 error:", repr(err))
            self._start_tone()
        self._level = 0.0
        self._stopping = False
        self._set_ramp(self._target_level(), ramp_s)

    def stop(self):
        """Fades volume to zero, update() then stops."""
        if self.playing and not self._stopping:
            self._stopping = True
            self._set_ramp(0.0, FADE_OUT_S)

    def update(self):
        if self._voice is None:
            return
        now = _now_ms()
        if self._decoder is not None and not self._stopping and not self._voice.playing:
            if now - self._started_ms < MIN_PLAY_MS:
                print("MP3 ended at once, fallback tone")
                self._start_tone()
            elif self._ended_ms is None:
                self._ended_ms = now
            elif now - self._ended_ms >= DRAIN_MS:
                print("MP3 finished")
                self._release()
                self.finished = True
                return
        if self._tone_until is not None and not self._stopping and now >= self._tone_until:
            print("Fallback tone finished")
            self.stop()
            self._finish_on_stop = True

        elapsed = now - self._ramp_start
        progress = min(1.0, elapsed / self._ramp_ms)
        shape = _fade_in_shape(progress) if self._ramp_to > self._ramp_from else progress
        self._level = self._ramp_from + (self._ramp_to - self._ramp_from) * shape
        self._voice.level = self._level
        if self._stopping and progress >= 1.0:
            self._release()
            self._stopping = False
            self.finished = self._finish_on_stop

    def _target_level(self):
        return LEVEL_MAX * self._volume / 100

    def _set_ramp(self, target, seconds):
        self._ramp_from = self._level
        self._ramp_to = target
        self._ramp_start = _now_ms()
        self._ramp_ms = max(1, int(seconds * 1000))

    def _open_voice(self, sample_rate, channels):
        self._mixer = audiomixer.Mixer(
            voice_count=1,
            buffer_size=MIXER_BUFFER_SIZE,
            channel_count=channels,
            bits_per_sample=16,
            samples_signed=True,
            sample_rate=sample_rate,
        )
        self._voice = self._mixer.voice[0]
        self._voice.level = 0.0
        self._i2s.play(self._mixer)

    def _start_tone(self):
        self._release()
        self._open_voice(TONE_RATE, 1)
        self._voice.play(self._tone, loop=True)
        self._tone_until = _now_ms() + TONE_PLAY_MS

    def _release(self):
        if self._voice is not None:
            self._voice.stop()
        self._i2s.stop()
        if self._mixer is not None:
            self._mixer.deinit()
        if self._decoder is not None:
            self._decoder.deinit()
        self._voice = None
        self._mixer = None
        self._decoder = None
        self._ended_ms = None
        self._tone_until = None
