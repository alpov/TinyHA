# TM1637: text, time and brightness. The display is written only on change, see ANALYZA.md 4.4
from tm1637_display import TM1637Display

import hw_pins

SEGMENTS = {
    "0": 0x3F, "1": 0x06, "2": 0x5B, "3": 0x4F, "4": 0x66,
    "5": 0x6D, "6": 0x7D, "7": 0x07, "8": 0x7F, "9": 0x6F,
    "-": 0x40, " ": 0x00,
    "O": 0x3F, "n": 0x54, "c": 0x58, "E": 0x79,  # OncE
    "'": 0x63, "C": 0x39,  # temperature, apostrophe = degree sign
}
COLON_BIT = 0x80
COLON_POS = 1
LEVEL_MAX = 7


class Display:
    def __init__(self, level=LEVEL_MAX):
        # auto_write off: set_segments sends at once and carries the set brightness too
        self._tm = TM1637Display(hw_pins.TM_CLK, hw_pins.TM_DIO, length=4, auto_write=False)
        self._level = level
        self._tm.brightness = level
        self._segments = None
        self._text = None
        self._colon = False

    @property
    def level(self):
        # Reading brightness from the library returns False while the display is on
        return self._level

    @level.setter
    def level(self, value):
        """0-7, None = off."""
        if value == self._level:
            return
        self._level = value
        self._tm.brightness = value
        if self._segments is not None:
            self._tm.set_segments(self._segments)

    def show(self, text, colon=False):
        """Shows 4 characters from the SEGMENTS table."""
        if text == self._text and colon == self._colon:
            return
        segments = bytearray(SEGMENTS[char] for char in text)
        if colon:
            segments[COLON_POS] |= COLON_BIT
        self._tm.set_segments(segments)
        self._segments = segments
        self._text = text
        self._colon = colon

    def show_time(self, hour, minute, colon):
        self.show("{:2d}{:02d}".format(hour, minute), colon)

    def show_no_time(self, colon):
        self.show("----", colon)

    def blank(self):
        self.show("    ")
