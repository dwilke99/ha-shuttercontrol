from engine.timecalc import DayFlags, SunTimes, add_minutes, calc_drive_times, in_period, js_day
from engine.defaults import apply_global_defaults
from datetime import date

SUN = SunTimes(sunrise="06:10", sunset="20:40", golden_hour="20:00", golden_hour_end="06:50")


def config(**kw):
    base = {
        "livingAutomatic": "livingSunriseSunset",
        "W_shutterUpLivingMin": "07:00", "W_shutterUpLivingMax": "07:30", "W_shutterDownLiving": "22:00",
        "WE_shutterUpLivingMin": "08:30", "WE_shutterUpLivingMax": "09:30", "WE_shutterDownLiving": "22:00",
        "sleepAutomatic": "sleepTime",
        "W_shutterUpSleepMin": "06:00", "W_shutterUpSleepMax": "07:30", "W_shutterDownSleep": "21:00",
        "WE_shutterUpSleepMin": "06:00", "WE_shutterUpSleepMax": "10:00", "WE_shutterDownSleep": "21:30",
        "astroDelayUp": "30", "astroDelayDown": "30",
    }
    base.update(kw)
    return apply_global_defaults(base)


def test_add_minutes_wraps():
    assert add_minutes("23:50", 20) == "00:10"
    assert add_minutes("06:10", "30") == "06:40"


def test_js_day():
    assert js_day(date(2026, 12, 20)) == 0  # Sunday
    assert js_day(date(2026, 12, 19)) == 6


def test_weekday_up_is_clamped_to_earliest():
    times = calc_drive_times(config(), SUN, DayFlags(day=3))
    # sunrise 06:10 + 30 = 06:40, earlier than 07:00 -> 07:00
    assert times.up["Living"] == "07:00"
    # sunset 20:40 + 30 = 21:10, earlier than 22:00 -> 21:10
    assert times.down["Living"] == "21:10"


def test_weekend_and_time_mode():
    times = calc_drive_times(config(), SUN, DayFlags(day=0))
    assert times.up["Living"] == "08:30"
    # "Time" mode takes the latest time and the configured down time
    assert times.up["Sleep"] == "10:00"
    assert times.down["Sleep"] == "21:00"  # Sunday evening: next day is a weekday


def test_friday_evening_uses_weekend_down():
    times = calc_drive_times(config(), SUN, DayFlags(day=5))
    assert times.down["Sleep"] == "21:30"
    assert times.up["Sleep"] == "07:30"


def test_holiday_tomorrow_and_holiday_control():
    times = calc_drive_times(config(), SUN, DayFlags(day=3, public_holiday_tomorrow=True))
    assert times.down["Sleep"] == "21:30"
    times = calc_drive_times(config(), SUN, DayFlags(day=3, holiday=True))
    assert times.up["Living"] == "08:30"


def test_period_wraps_year_end():
    assert in_period(date(2026, 12, 20), "01.12.", "06.01.")
    assert in_period(date(2027, 1, 3), "01.12.", "06.01.")
    assert not in_period(date(2027, 2, 1), "01.12.", "06.01.")
