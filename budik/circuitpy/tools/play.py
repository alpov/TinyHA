# Plays an MP3 in a loop until stopped (Ctrl-C or disconnect).
# Audio plays a track once, after it ends it is started again.
import time

from audio import Audio

MP3_PATH = "/alarm1.mp3"
RAMP_S = 2
VOLUME = 100  # percent, 100 % = the LEVEL_MAX ceiling in audio.py


def main():
    print("== Playing", MP3_PATH, "in a loop, volume", VOLUME, "%, exit with Ctrl-C ==")
    audio = Audio(VOLUME)
    audio.start(MP3_PATH, RAMP_S)
    while True:
        audio.update()
        if audio.finished:
            audio.start(MP3_PATH, RAMP_S)
        time.sleep(0.01)
