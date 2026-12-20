"""Calculation of the drive times, ported from shuttercontrol's shutterDriveCalc.

All times are "HH:MM" strings in local time, like in the adapter. The functions are pure so
they can be tested without Home Assistant.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

AREAS = ("Living", "Sleep", "Children")
AREA_KEYS = {"Living": "living", "Sleep": "sleep", "Children": "children"}


def hhmm(value: datetime) -> str:
    """Format a datetime like the adapter does (hours and minutes, zero padded)."""
    return f"{value.hour:02d}:{value.minute:02d}"


def add_minutes(time: str, mins_to_add: Any) -> str:
    """Port of addMinutes: adds minutes to "HH:MM", wrapping at midnight."""
    hours, minutes = time.split(":")[:2]
    mins = int(hours) * 60 + int(minutes) + int(float(mins_to_add or 0))
    mins %= 24 * 60
    return f"{mins // 60:02d}:{mins % 60:02d}"


def _parts(value: Any) -> tuple[int, int] | None:
    if not isinstance(value, str):
        return None
    parts = value.split(":")
    if len(parts) < 2:
        return None
    try:
        return int(parts[0]), int(parts[1])
    except ValueError:
        return None


def is_later(value: Any, limit: Any) -> bool:
    a, b = _parts(value), _parts(limit)
    return a is not None and b is not None and a > b


def is_earlier(value: Any, limit: Any) -> bool:
    a, b = _parts(value), _parts(limit)
    return a is not None and b is not None and a < b


def is_equal(value: Any, limit: Any) -> bool:
    a, b = _parts(value), _parts(limit)
    return a is not None and b is not None and a == b


def js_day(day: date) -> int:
    """Day of week like JavaScript's getDay(): 0 = Sunday ... 6 = Saturday."""
    return (day.weekday() + 1) % 7


@dataclass
class SunTimes:
    """Sun times of one day as "HH:MM" (before the astro delays are added)."""

    sunrise: str
    sunset: str
    golden_hour: str  # evening, sun at 6 degrees
    golden_hour_end: str  # morning, sun at 6 degrees


@dataclass
class DayFlags:
    """Everything that decides between week and weekend times."""

    day: int  # JavaScript day of week of today
    holiday: bool = False  # control.Holiday
    schoolfree_control: bool = False  # control.schoolfree
    public_holiday: bool = False  # holiday adapter: today
    public_holiday_tomorrow: bool = False
    schoolfree_today: bool = False  # schoolfree adapter: today
    schoolfree_tomorrow: bool = False


@dataclass
class DriveTimes:
    sunrise: str
    sunset: str
    golden_hour: str
    golden_hour_end: str
    sunrise_raw: str
    sunset_raw: str
    golden_hour_raw: str
    golden_hour_end_raw: str
    up: dict[str, str]
    down: dict[str, str]


def calc_drive_times(config: dict[str, Any], sun: SunTimes, flags: DayFlags) -> DriveTimes:
    """Port of shutterDriveCalc (time part)."""
    sunrise = add_minutes(sun.sunrise, config.get("astroDelayUp", 0))
    sunset = add_minutes(sun.sunset, config.get("astroDelayDown", 0))
    golden_hour = add_minutes(sun.golden_hour, config.get("astroDelayDown", 0))
    golden_hour_end = add_minutes(sun.golden_hour_end, config.get("astroDelayUp", 0))
    sat_is_week = config.get("satIsWeek") is True
    day = flags.day

    up: dict[str, str] = {}
    down: dict[str, str] = {}
    for area in AREAS:
        key = AREA_KEYS[area]
        automatic = config.get(f"{key}Automatic")
        if automatic == f"{key}GoldenHour":
            astro_up, astro_down = golden_hour_end, golden_hour
        else:
            # SunriseSunset, and the adapter keeps the sunrise/sunset values for "Time"
            astro_up, astro_down = sunrise, sunset
        school_area = config.get(f"schoolfree{area}Area") is True

        weekend_up = (
            (day == 6 and not sat_is_week)
            or day == 0
            or flags.holiday
            or (flags.schoolfree_control and school_area)
            or flags.public_holiday
            or (flags.schoolfree_today and school_area)
        )
        weekend_down = (
            (day == 5 and not sat_is_week)
            or day == 6
            or flags.holiday
            or (flags.schoolfree_control and school_area)
            or flags.public_holiday_tomorrow
            or (flags.schoolfree_tomorrow and school_area)
        )
        prefix_up = "WE" if weekend_up else "W"
        up_min = config.get(f"{prefix_up}_shutterUp{area}Min")
        up_max = config.get(f"{prefix_up}_shutterUp{area}Max")
        if automatic == f"{key}Time":
            up_time = up_max
        else:
            up_time = _clamp_up(astro_up, up_min, up_max)
            if up_time is None:
                up_time = up_max
        up[area] = up_time

        prefix_down = "WE" if weekend_down else "W"
        down_conf = config.get(f"{prefix_down}_shutterDown{area}")
        if automatic == f"{key}Time":
            down[area] = down_conf
        elif weekend_down or day == 0 or (day < 5 and not sat_is_week) or (day < 6 and sat_is_week):
            # the earlier of the configured time and the astro time
            down[area] = down_conf if is_earlier(down_conf, astro_down) else astro_down
        else:
            down[area] = astro_down

    return DriveTimes(
        sunrise=sunrise,
        sunset=sunset,
        golden_hour=golden_hour,
        golden_hour_end=golden_hour_end,
        sunrise_raw=sun.sunrise,
        sunset_raw=sun.sunset,
        golden_hour_raw=sun.golden_hour,
        golden_hour_end_raw=sun.golden_hour_end,
        up=up,
        down=down,
    )


def _clamp_up(astro: str, earliest: Any, latest: Any) -> str | None:
    """Up time between the earliest and the latest time, otherwise the astro time."""
    if is_later(astro, latest):
        return latest
    if is_later(astro, earliest) and is_earlier(astro, latest):
        return astro
    if is_equal(earliest, latest):
        return latest
    if is_equal(astro, latest):
        return astro
    if is_earlier(astro, earliest):
        return earliest
    if is_equal(astro, earliest):
        return astro
    return None


def area_start_offsets(times: DriveTimes, counts: dict[str, int], auto: dict[str, bool]) -> dict[str, dict[str, int]]:
    """Port of delayCalc: how many drives an area waits when areas share a time.

    counts holds the number of enabled shutters per typeUp/typeDown value with the keys
    "up:living", "up:living-auto", "down:sleep", ... The sleep area waits for the living area
    when both have the same time, the children area waits for both.
    """
    delay_up = delay_down = delay_up_children = delay_down_children = 0
    if times.up["Living"] == times.up["Sleep"]:
        delay_up += counts.get("up:living", 0)
        if auto.get("Living"):
            delay_up += counts.get("up:living-auto", 0)
    if times.up["Sleep"] == times.up["Children"]:
        delay_up_children = delay_up + counts.get("up:sleep", 0)
        if auto.get("Sleep"):
            delay_up_children += counts.get("up:sleep-auto", 0)
    if times.down["Living"] == times.down["Sleep"]:
        delay_down += counts.get("down:living", 0)
        if auto.get("Living"):
            delay_down += counts.get("down:living-auto", 0)
    if times.down["Sleep"] == times.down["Children"]:
        delay_down_children = delay_down + counts.get("down:sleep", 0)
        if auto.get("Sleep"):
            delay_down_children += counts.get("down:sleep-auto", 0)
    return {
        "up": {"Living": 0, "Sleep": delay_up, "Children": delay_up_children},
        "down": {"Living": 0, "Sleep": delay_down, "Children": delay_down_children},
    }


def in_period(today: date, start: Any, end: Any) -> bool:
    """Port of IsSummerTime: is today inside a "DD.MM." period (may wrap the year end)."""
    start_md, end_md = _month_day(start), _month_day(end)
    if start_md is None or end_md is None:
        return False
    current = today.month * 100 + today.day
    if start_md <= end_md:
        return start_md <= current <= end_md
    return current >= start_md or current <= end_md


def _month_day(value: Any) -> int | None:
    parts = str(value if value is not None else "").split(".")
    if len(parts) < 2:
        return None
    try:
        day, month = int(parts[0]), int(parts[1])
    except ValueError:
        return None
    if not (1 <= day <= 31 and 1 <= month <= 12):
        return None
    return month * 100 + day


def next_occurrence(now: datetime, time: str) -> datetime:
    """Next datetime at "HH:MM" (today or tomorrow)."""
    hours, minutes = (int(x) for x in time.split(":")[:2])
    candidate = now.replace(hour=hours, minute=minutes, second=0, microsecond=0)
    if candidate <= now:
        candidate += timedelta(days=1)
    return candidate
