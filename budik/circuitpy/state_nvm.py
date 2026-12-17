# Alarms and volume in microcontroller.nvm, see ANALYZA.md 5.
# Block: magic, version, data, CRC-16. Written whole at once and only on change.
import struct

from alarm import DAY_CHOICES, Alarm

MAGIC = b"BK"
VERSION = 2  # version 1 also had a brightness offset
# Per alarm: enabled, hour, minute, day choice index. Then volume.
_FORMAT = "<2sB" + "BBBB" * 2 + "B"
_BODY_SIZE = struct.calcsize(_FORMAT)
SIZE = _BODY_SIZE + 2

VOLUME_MAX = 100
ALARM_COUNT = 2


def crc16(data):
    """CRC-16/CCITT-FALSE."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else crc << 1
            crc &= 0xFFFF
    return crc


def encode(alarms, volume):
    fields = [MAGIC, VERSION]
    for alarm in alarms:
        fields += [1 if alarm.enabled else 0, alarm.hour, alarm.minute,
                   DAY_CHOICES.index(alarm.days)]
    fields.append(volume)
    body = struct.pack(_FORMAT, *fields)
    return body + struct.pack("<H", crc16(body))


def decode(data):
    """Returns (alarms, volume), None for invalid content."""
    if len(data) < SIZE:
        return None
    body = bytes(data[:_BODY_SIZE])
    if struct.unpack("<H", bytes(data[_BODY_SIZE:SIZE]))[0] != crc16(body):
        return None
    fields = struct.unpack(_FORMAT, body)
    if fields[0] != MAGIC or fields[1] != VERSION:
        return None
    alarms = []
    for i in range(ALARM_COUNT):
        enabled, hour, minute, days = fields[2 + 4 * i:6 + 4 * i]
        if enabled > 1 or hour > 23 or minute > 59 or days >= len(DAY_CHOICES):
            return None
        alarms.append(Alarm(enabled == 1, hour, minute, DAY_CHOICES[days]))
    volume = fields[-1]
    if volume > VOLUME_MAX:
        return None
    return alarms, volume


class Store:
    def __init__(self, nvm=None):
        if nvm is None:
            import microcontroller
            nvm = microcontroller.nvm
        self._nvm = nvm
        self._saved = None

    def load(self):
        data = bytes(self._nvm[0:SIZE])
        state = decode(data)
        if state is not None:
            self._saved = data
        return state

    def save(self, alarms, volume):
        """Returns True if it wrote. Each write is a flash erase cycle."""
        data = encode(alarms, volume)
        if data == self._saved:
            return False
        self._nvm[0:SIZE] = data
        self._saved = data
        return True
