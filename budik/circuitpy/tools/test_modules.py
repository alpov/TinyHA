# Modules display.py and audio.py: running together, MP3 loop, fallback tone, memory stability.
import gc
import os
import time

from audio import Audio
from display import Display

MP3_PATH = "/alarm1.mp3"
LOOP_PATH = "/tools/test_loop.mp3"
MISSING_PATH = "/missing.mp3"

VOLUME = 50
RAMP_S = 5
PLAY_S = 15
LOOP_PLAY_S = 15
TONE_PLAY_S = 3
REPEAT_COUNT = 5
DISPLAY_STEP_MS = 100
STEP_S = 2


def now_ms():
    return time.monotonic_ns() // 1000000


def elapsed_ms(start_ns):
    return (time.monotonic_ns() - start_ns) // 1000000


def run_loop(audio, display, seconds):
    """Main loop model: display changes every 100 ms. Returns the longest times in ms."""
    end = now_ms() + seconds * 1000
    next_show = 0
    minutes = 0
    max_display = 0
    max_audio = 0
    while now_ms() < end:
        start = time.monotonic_ns()
        audio.update()
        max_audio = max(max_audio, elapsed_ms(start))
        if now_ms() >= next_show:
            next_show = now_ms() + DISPLAY_STEP_MS
            minutes += 1
            start = time.monotonic_ns()
            display.show_time(minutes // 60 % 24, minutes % 60, minutes % 2 == 0)
            max_display = max(max_display, elapsed_ms(start))
        time.sleep(0.01)
    return max_display, max_audio


def stop_and_wait(audio):
    audio.stop()
    while audio.playing:
        audio.update()
        time.sleep(0.01)


def test_display(display):
    for text, colon, note in (
        ("1-5 ", False, "Day choice 1-5"),
        ("6-7 ", False, "Day choice 6-7"),
        ("1-7 ", False, "Day choice 1-7"),
        ("----", True, "No time, colon lit"),
    ):
        print(note)
        display.show(text, colon)
        time.sleep(STEP_S)
    print("Time 7:05, no leading zero, brightness 0 then 7")
    display.level = 0
    display.show_time(7, 5, True)
    time.sleep(STEP_S)
    display.level = 7
    time.sleep(STEP_S)


def test_concurrent(audio, display):
    print("Ramp", RAMP_S, "s together with the display, listen for dropouts")
    audio.volume = VOLUME
    audio.start(MP3_PATH, RAMP_S)
    max_display, max_audio = run_loop(audio, display, PLAY_S)
    print("Longest ms: display", max_display, "audio.update", max_audio)
    print("Playing:", audio.playing)
    stop_and_wait(audio)
    print("Stopped")


def test_loop(audio, display):
    try:
        os.stat(LOOP_PATH)
    except OSError:
        print("Loop skipped, missing", LOOP_PATH)
        return
    print("Short track once, should end by itself without a cut, watching", LOOP_PLAY_S, "s")
    audio.start(LOOP_PATH, 0.5)
    run_loop(audio, display, LOOP_PLAY_S)
    print("Playing:", audio.playing, "finished:", audio.finished)
    stop_and_wait(audio)


def test_fallback(audio, display):
    print("Missing file, the fallback tone should sound")
    audio.start(MISSING_PATH, 0.5)
    run_loop(audio, display, TONE_PLAY_S)
    stop_and_wait(audio)


def test_repeat(audio, display):
    print("Repeated start and stop, RAM must not drop")
    for i in range(REPEAT_COUNT):
        audio.start(MP3_PATH, 0.2)
        run_loop(audio, display, 1)
        stop_and_wait(audio)
        gc.collect()
        print(i, "RAM free kB:", gc.mem_free() // 1024)


def main():
    print("== Modules ==")
    display = Display()
    audio = Audio()
    gc.collect()
    print("RAM free kB:", gc.mem_free() // 1024)

    test_display(display)
    test_concurrent(audio, display)
    test_loop(audio, display)
    test_fallback(audio, display)
    test_repeat(audio, display)

    display.blank()
    print("== end ==")
