# M3: tone, channel merge, volume, silence after stop() and MP3.
import array
import gc
import math
import os
import time

import audiobusio
import audiocore
import audiomixer
import audiomp3

import hw_pins

SAMPLE_RATE = 32000
TONE_HZ = 1000
AMPLITUDE = 30000

LEVEL_TEST = 0.1
LEVEL_STEPS = (0.05, 0.1, 0.2, 0.3, 0.4, 0.5)  # app ceiling is 0.4, see ANALYZA.md 4.3

MP3_PATH = "/alarm1.mp3"
MP3_PLAY_S = 20
MP3_FADE_S = 3
MP3_BUFFER_SIZE = 16 * 1024
RATES_SUPPORTED = (8000, 16000, 32000, 44100, 48000, 88200, 96000)


def make_tone(channels, left=True, right=True):
    period = SAMPLE_RATE // TONE_HZ
    buffer = array.array("h", (0 for _ in range(period * channels)))
    for i in range(period):
        value = int(AMPLITUDE * math.sin(2 * math.pi * i / period))
        if channels == 1:
            buffer[i] = value
        else:
            buffer[2 * i] = value if left else 0
            buffer[2 * i + 1] = value if right else 0
    return audiocore.RawSample(buffer, channel_count=channels, sample_rate=SAMPLE_RATE)


def start_mixer(i2s, sample_rate, channels):
    i2s.stop()
    mixer = audiomixer.Mixer(
        voice_count=1,
        buffer_size=4096,
        channel_count=channels,
        bits_per_sample=16,
        samples_signed=True,
        sample_rate=sample_rate,
    )
    mixer.voice[0].level = 0.0
    i2s.play(mixer)
    return mixer


def fade(voice, start, end, seconds):
    steps = max(1, int(seconds / 0.02))
    for i in range(1, steps + 1):
        voice.level = start + (end - start) * i / steps
        time.sleep(0.02)


def play_tone(i2s, sample, channels, level, seconds, note):
    print(note)
    voice = start_mixer(i2s, SAMPLE_RATE, channels).voice[0]
    voice.play(sample, loop=True)
    fade(voice, 0.0, level, 0.2)
    time.sleep(seconds)
    fade(voice, level, 0.0, 0.2)
    voice.stop()
    i2s.stop()


def test_channels(i2s):
    play_tone(i2s, make_tone(2, right=False), 2, LEVEL_TEST, 2, "Left channel only")
    play_tone(i2s, make_tone(2, left=False), 2, LEVEL_TEST, 2, "Right channel only")
    print("Both heard = the module mixes stereo. Only one = SD is not in the mix range.")


def test_levels(i2s, tone):
    for level in LEVEL_STEPS:
        play_tone(i2s, tone, 1, level, 2, "Level {}".format(level))


def test_mp3(i2s, buffer):
    try:
        os.stat(MP3_PATH)
    except OSError:
        print("MP3 skipped, missing", MP3_PATH)
        return

    decoder = audiomp3.MP3Decoder(MP3_PATH, buffer)
    print("MP3 Hz:", decoder.sample_rate, "channels:", decoder.channel_count)
    if decoder.sample_rate not in RATES_SUPPORTED:
        print("WARNING: MAX98357 does not support this sample rate")

    voice = start_mixer(i2s, decoder.sample_rate, decoder.channel_count).voice[0]
    voice.play(decoder)
    start = time.monotonic()
    fade(voice, 0.0, LEVEL_TEST, MP3_FADE_S)
    while voice.playing and time.monotonic() - start < MP3_PLAY_S:
        time.sleep(0.1)
    fade(voice, LEVEL_TEST, 0.0, 0.5)

    elapsed = time.monotonic() - start
    print("Decoded s:", decoder.samples_decoded / decoder.sample_rate, "run s:", elapsed)
    voice.stop()
    i2s.stop()
    decoder.deinit()


def main():
    print("== M3 sound ==")
    # The decoder needs contiguous memory, so allocate right at the start
    mp3_buffer = bytearray(MP3_BUFFER_SIZE)
    gc.collect()
    print("RAM free kB:", gc.mem_free() // 1024)

    i2s = audiobusio.I2SOut(hw_pins.I2S_BCLK, hw_pins.I2S_LRCLK, hw_pins.I2S_DIN)
    tone = make_tone(1)

    play_tone(i2s, tone, 1, LEVEL_TEST, 3, "Mono 1 kHz")
    test_channels(i2s)
    test_levels(i2s, tone)

    print("After stop() expect 5 s of silence without noise")
    time.sleep(5)

    test_mp3(i2s, mp3_buffer)

    play_tone(i2s, tone, 1, LEVEL_TEST, 1, "Repeated start after stop()")
    i2s.deinit()
    gc.collect()
    print("RAM free kB:", gc.mem_free() // 1024)
    print("== end ==")
