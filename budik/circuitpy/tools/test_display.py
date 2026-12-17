# M1: digit order, brightness, dots and colon. Read the result off the display.
import time

from tm1637_display import TM1637Display

import hw_pins

STEP_S = 3
SEG_ZERO = 0x3F
SEG_ALL = 0xFF
SEG_DOT = 0x80
SEG_1234 = (0x06, 0x5B, 0x4F, 0x66)


def show(display, segments, note):
    print(note)
    display.set_segments(bytes(segments))
    time.sleep(STEP_S)


def test_brightness(display):
    for level in range(8):
        display.brightness = level
        show(display, (SEG_ALL, ) * 4, "Brightness {}/7, all segments and dots".format(level))


def test_dots(display):
    for pos in range(4):
        segments = [SEG_ZERO] * 4
        segments[pos] |= SEG_DOT
        show(display, segments, "Bit 7 at position {}: what lit up?".format(pos))


def test_clock(display):
    print("Clock 12:34, bit 7 at position 1 blinks at 1 Hz")
    for i in range(10):
        segments = list(SEG_1234)
        if i % 2 == 0:
            segments[1] |= SEG_DOT
        display.set_segments(bytes(segments))
        time.sleep(0.5)


def main():
    print("== M1 display ==")
    # auto_write off: set_segments sends at once and carries the set brightness too
    display = TM1637Display(hw_pins.TM_CLK, hw_pins.TM_DIO, length=4, auto_write=False)

    display.brightness = 7
    show(display, SEG_1234, "Expect 1234 from left to right")
    test_brightness(display)

    display.brightness = 7
    test_dots(display)
    test_clock(display)

    display.clear()
    print("== end ==")
