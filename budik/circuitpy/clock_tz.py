# UTC to Europe/Prague local time and keeping time between syncs, see ANALYZA.md 4.1
import time

SECONDS_PER_DAY = 86400
CET_OFFSET_S = 3600
CEST_OFFSET_S = 7200
NS_PER_S = 1000000000


def _days_from_civil(year, month, day):
    if month <= 2:
        year -= 1
    era = year // 400
    year_of_era = year - era * 400
    shifted_month = month - 3 if month > 2 else month + 9
    day_of_year = (153 * shifted_month + 2) // 5 + day - 1
    day_of_era = year_of_era * 365 + year_of_era // 4 - year_of_era // 100 + day_of_year
    return era * 146097 + day_of_era - 719468


def _civil_from_days(days):
    days += 719468
    era = days // 146097
    day_of_era = days - era * 146097
    year_of_era = (day_of_era - day_of_era // 1460 + day_of_era // 36524 - day_of_era // 146096) // 365
    day_of_year = day_of_era - (365 * year_of_era + year_of_era // 4 - year_of_era // 100)
    shifted_month = (5 * day_of_year + 2) // 153
    day = day_of_year - (153 * shifted_month + 2) // 5 + 1
    month = shifted_month + 3 if shifted_month < 10 else shifted_month - 9
    year = year_of_era + era * 400
    if month <= 2:
        year += 1
    return year, month, day


def weekday(days):
    """1 = Monday, 7 = Sunday."""
    return (days + 3) % 7 + 1


def _last_sunday_1utc(year, month):
    """Moment of the DST change, March and October have 31 days."""
    last = _days_from_civil(year, month, 31)
    last -= weekday(last) % 7
    return last * SECONDS_PER_DAY + 3600


def utc_offset_s(utc_s):
    year = _civil_from_days(utc_s // SECONDS_PER_DAY)[0]
    if _last_sunday_1utc(year, 3) <= utc_s < _last_sunday_1utc(year, 10):
        return CEST_OFFSET_S
    return CET_OFFSET_S


def local_seconds(utc_s):
    """Local time in seconds since 1970, day = local_s // SECONDS_PER_DAY."""
    return utc_s + utc_offset_s(utc_s)


def to_local(utc_s):
    """Returns (year, month, day, hour, minute, second, weekday 1-7)."""
    local_s = local_seconds(utc_s)
    days = local_s // SECONDS_PER_DAY
    second_of_day = local_s - days * SECONDS_PER_DAY
    year, month, day = _civil_from_days(days)
    hour = second_of_day // 3600
    minute = second_of_day // 60 % 60
    return year, month, day, hour, minute, second_of_day % 60, weekday(days)


class Clock:
    def __init__(self):
        self._offset_ns = None
        self._synced_at_ns = 0

    @property
    def valid(self):
        return self._offset_ns is not None

    @property
    def sync_age_s(self):
        return (time.monotonic_ns() - self._synced_at_ns) // NS_PER_S

    def set_utc_ns(self, utc_ns):
        now = time.monotonic_ns()
        self._offset_ns = utc_ns - now
        self._synced_at_ns = now

    def local_s(self):
        """Local time per local_seconds(), None without sync."""
        if not self.valid:
            return None
        return local_seconds((time.monotonic_ns() + self._offset_ns) // NS_PER_S)

    def local(self):
        """Local time per to_local(), None without sync."""
        if not self.valid:
            return None
        return to_local((time.monotonic_ns() + self._offset_ns) // NS_PER_S)
