"""Default configuration values.

The keys are the ones of the ioBroker.shuttercontrol adapter (io-package.json
"native" and the shutter rows in "events"), so an exported adapter configuration
can be used unchanged. Values are the adapter defaults of version 3.0.2.
"""
from __future__ import annotations

from typing import Any

GLOBAL_DEFAULTS: dict[str, Any] = {
    'UseAstro': True,
    'publicHolidays': True,
    'publicHolInstance': '',
    'HolidayDP': '',
    'schoolfreeDP': '',
    'UseSunMode': True,
    'currentShutterState': False,
    'currentShutterStateTime': 60,
    'blockManuMode': False,
    'shutterStateRound': 1,
    'satIsWeek': False,
    'W_shutterDownLiving': '22:00',
    'W_shutterUpLivingMin': '05:00',
    'W_shutterUpLivingMax': '06:00',
    'WE_shutterDownLiving': '22:00',
    'WE_shutterUpLivingMin': '05:00',
    'WE_shutterUpLivingMax': '06:00',
    'driveDelayUpLiving': 10,
    'driveHeightUpLiving': 100,
    'driveHeightDownLiving': 0,
    'triggerAutoLiving': '',
    'livingAutomatic': 'livingSunriseSunset',
    'W_shutterUpSleepMax': '06:30',
    'W_shutterUpSleepMin': '06:00',
    'W_shutterDownSleep': '20:00',
    'WE_shutterUpSleepMax': '06:30',
    'WE_shutterUpSleepMin': '06:00',
    'WE_shutterDownSleep': '21:00',
    'driveDelayUpSleep': 10,
    'driveHeightUpSleep': 100,
    'driveHeightDownSleep': 0,
    'triggerAutoSleep': '',
    'sleepAutomatic': 'sleepSunriseSunset',
    'W_shutterUpChildrenMax': '06:30',
    'W_shutterUpChildrenMin': '06:00',
    'W_shutterDownChildren': '20:00',
    'WE_shutterUpChildrenMax': '06:30',
    'WE_shutterUpChildrenMin': '06:00',
    'WE_shutterDownChildren': '21:00',
    'driveDelayUpChildren': 10,
    'driveHeightUpChildren': 100,
    'driveHeightDownChildren': 0,
    'triggerAutoChildren': '',
    'childrenAutomatic': 'childrenSunriseSunset',
    'astroDelayUp': 30,
    'longitude': '',
    'latitude': '',
    'astroDelayDown': 30,
    'driveHeightUpAstro': 100,
    'driveHeightDownAstro': 0,
    'driveDelayUpAstro': 10,
    'sleepEnum': '',
    'livingEnum': '',
    'livingEnumAuto': '',
    'sleepEnumAuto': '',
    'sunMonthStart': 5,
    'sunMonthEnd': 9,
    'sun_shutterUp': '19:00',
    'sun_shutterDown': '10:00',
    'sunProtecEnum': '',
    'driveHeightSun': 30,
    'sunProtEndElevation': 10,
    'LateAllDown': False,
    'LateAllDownTime': '22:15',
    'SummerStart': '01.03.',
    'SummerEnd': '30.09.',
    'XMasStart': '01.12.',
    'XMasEnd': '06.01.',
    'useXmasLevel': False,
    'betweenPosition': False,
    'noGoTime': 0,
    'betweenPositionTime': '22:00',
    'schoolfree': False,
    'schoolfreeSleepArea': False,
    'schoolfreeLivingArea': False,
    'schoolfreeChildrenArea': True,
    'schoolfreeInstance': '',
    'lightsensorDown': 400,
    'lightsensorDownTime': '16:00',
    'lightsensorUp': 500,
    'lightsensorUpTime': '05:00',
    'lightsensorUpDown': '',
    'alarmWind1Level': 100,
    'alarmWind2Level': 100,
    'alarmRainLevel': 100,
    'alarmFrostLevel': 80,
    'alarmFireLevel': 100,
    'alarmWind1': '',
    'alarmWind2': '',
    'alarmRain': '',
    'alarmFrost': '',
    'alarmFire': '',
    'heatProtection': False,
}

# Defaults that shuttercontrol applies to every shutter row on start (shutterConfigCheck).
SHUTTER_DEFAULTS: dict[str, Any] = {
    "enabled": True,
    "shutterName": "",
    "name": "",
    "triggerID": "",
    "triggerState": "none",
    "triggerStateTilted": "none",
    "typeUp": "sunrise",
    "typeDown": "sunset",
    "heightUp": "100",
    "heightDown": "0",
    "triggerDrive": "100",
    "triggerDriveTildet": None,  # falls back to triggerDrive
    "triggerChange": "off",
    "elevation": "8",
    "type": "in- & outside temperature and direction",
    "heightDownSun": "30",
    "direction": "120",
    "directionRange": "50",
    "tempInside": "23",
    "tempSensor": "",
    "outsideTempSensor": "",
    "tempOutside": "23",
    "lightSensor": "",
    "valueLight": "15",
    "autoDrive": "off",
    "hysteresisOutside": "5",
    "hysteresisInside": "5",
    "hysteresisLight": "5",
    "XmasLevel": "0",
    "betweenPositionLevel": "50",
    "trigDelyUp": "0",
    "trigDelyDown": "0",
    "sunProtectEndDely": "0",
    "LateDown": False,
    "inSummerNotDown": False,
    "KeepSunProtect": False,
    "driveAfterClose": False,
    "useXmasLevel": False,
    "betweenPosition": False,
    "useOpenWindowLevel": False,
    "heatProtection": False,
    "tempHeatProtection": "30",
    "enableAlarmWind1": False,
    "enableAlarmWind2": False,
    "enableAlarmRain": False,
    "enableAlarmFrost": False,
    "enableAlarmFire": False,
    "lightValueDown": "",
    "lightValueUp": "",
    "ignoreTriggerAutoState": False,
}

# Keys of the global configuration that hold an ioBroker object id (an entity id in HA).
GLOBAL_ENTITY_KEYS = (
    "HolidayDP",
    "schoolfreeDP",
    "triggerAutoLiving",
    "triggerAutoSleep",
    "triggerAutoChildren",
    "lightsensorUpDown",
    "alarmWind1",
    "alarmWind2",
    "alarmRain",
    "alarmFrost",
    "alarmFire",
)

# Additional global keys of this integration (no ioBroker counterpart): entities that replace
# the feiertage and schoolfree adapter instances.
EXTRA_GLOBAL_DEFAULTS: dict[str, Any] = {
    "publicHolidayTodayEntity": "",
    "publicHolidayTomorrowEntity": "",
    "schoolfreeTodayEntity": "",
    "schoolfreeTomorrowEntity": "",
    # True when the entity is on on normal days (e.g. a workday sensor)
    "publicHolidayInverted": False,
    "schoolfreeInverted": False,
    "dryRun": False,
}

# Keys of a shutter row that hold an ioBroker object id (an entity id in HA).
SHUTTER_ENTITY_KEYS = ("name", "triggerID", "tempSensor", "outsideTempSensor", "lightSensor")


def _filled(value: Any) -> bool:
    return value is not None and value != ""


def apply_global_defaults(config: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of the global configuration with all missing keys filled."""
    result = {**GLOBAL_DEFAULTS, **EXTRA_GLOBAL_DEFAULTS}
    result.update({k: v for k, v in config.items() if k != "events"})
    return result


def apply_shutter_defaults(row: dict[str, Any]) -> dict[str, Any]:
    """Fill a shutter row like shuttercontrol's shutterConfigCheck does.

    Text values use the adapter's `value ? value : default`, so every falsy value
    (empty, 0, missing) is replaced; booleans are only replaced when missing.
    """
    result = dict(row)
    for key, default in SHUTTER_DEFAULTS.items():
        value = result.get(key)
        if isinstance(default, bool):
            if value is None:
                result[key] = default
            elif value in ("true", "false"):
                result[key] = value == "true"
        elif key == "triggerDriveTildet":
            continue
        elif not value:
            result[key] = default
    if not result.get("triggerDriveTildet"):
        result["triggerDriveTildet"] = result["triggerDrive"]
    return result
