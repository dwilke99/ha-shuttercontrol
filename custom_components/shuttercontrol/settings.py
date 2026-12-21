"""Forms for the settings: which field is edited how.

The keys are the ones of the ioBroker adapter. Values are stored like the adapter stores them
(numbers as text, times as "HH:MM"), so an imported and an edited configuration look the same.
"""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.data_entry_flow import section
from homeassistant.helpers import selector

from .engine.defaults import GLOBAL_DEFAULTS, SHUTTER_DEFAULTS

Field = tuple[str, str, dict[str, Any]]

FLAG_DOMAINS = ["binary_sensor", "input_boolean", "switch", "calendar", "schedule", "sensor"]
CONTACT_DOMAINS = ["binary_sensor", "sensor", "input_boolean", "input_select"]
NUMBER_DOMAINS = ["sensor", "input_number", "number"]
AREAS = {"living": "Living", "sleep": "Sleep", "children": "Children"}


def _time(key: str) -> Field:
    return (key, "time", {})


def _num(key: str, low: float, high: float, unit: str | None = None, step: float = 1) -> Field:
    return (key, "num", {"min": low, "max": high, "unit": unit, "step": step})


def _bool(key: str) -> Field:
    return (key, "bool", {})


def _entity(key: str, domains: list[str]) -> Field:
    return (key, "entity", {"domains": domains})


def _select(key: str, options: list[tuple[str, str]], custom: bool = False) -> Field:
    return (key, "select", {"options": options, "custom": custom})


def _text(key: str) -> Field:
    return (key, "text", {})


def area_fields(key: str) -> list[Field]:
    area = AREAS[key]
    return [
        _select(f"{key}Automatic", [
            (f"{key}Time", "Nur Zeit (späteste Hochfahrzeit, feste Runterfahrzeit)"),
            (f"{key}SunriseSunset", "Sonnenauf-/untergang, begrenzt durch die Zeiten"),
            (f"{key}GoldenHour", "Goldene Stunde, begrenzt durch die Zeiten"),
        ]),
        _time(f"W_shutterUp{area}Min"),
        _time(f"W_shutterUp{area}Max"),
        _time(f"W_shutterDown{area}"),
        _time(f"WE_shutterUp{area}Min"),
        _time(f"WE_shutterUp{area}Max"),
        _time(f"WE_shutterDown{area}"),
        _num(f"driveDelayUp{area}", 0, 300, "s"),
        _entity(f"triggerAuto{area}", FLAG_DOMAINS),
        _bool(f"schoolfree{area}Area"),
    ]


GENERAL_FIELDS: list[Field] = [
    _num("astroDelayUp", -180, 180, "min"),
    _num("astroDelayDown", -180, 180, "min"),
    _num("driveDelayUpAstro", 0, 300, "s"),
    _num("sunProtEndElevation", 0, 90, "°"),
    _time("betweenPositionTime"),
    _bool("LateAllDown"),
    _time("LateAllDownTime"),
    _text("SummerStart"),
    _text("SummerEnd"),
    _text("XMasStart"),
    _text("XMasEnd"),
    _num("noGoTime", 0, 600, "min"),
    _bool("satIsWeek"),
    _entity("HolidayDP", FLAG_DOMAINS),
    _entity("schoolfreeDP", FLAG_DOMAINS),
    _bool("currentShutterState"),
    _num("currentShutterStateTime", 0, 600, "s"),
    _select("shutterStateRound", [("1", "1 %"), ("5", "5 %"), ("10", "10 %")]),
    _bool("blockManuMode"),
]

BRIGHTNESS_FIELDS: list[Field] = [
    _entity("lightsensorUpDown", NUMBER_DOMAINS),
    _num("lightsensorDown", 0, 200000, "lx"),
    _time("lightsensorDownTime"),
    _num("lightsensorUp", 0, 200000, "lx"),
    _time("lightsensorUpTime"),
]

ALARM_FIELDS: list[Field] = [
    field
    for name in ("Wind1", "Wind2", "Rain", "Frost", "Fire")
    for field in (_entity(f"alarm{name}", FLAG_DOMAINS), _num(f"alarm{name}Level", 0, 100, "%"))
]

TYPE_UP = [
    ("living", "Wohnbereich"), ("living-auto", "Wohnbereich (Automatik)"),
    ("sleep", "Schlafbereich"), ("sleep-auto", "Schlafbereich (Automatik)"),
    ("children", "Kinderbereich"), ("children-auto", "Kinderbereich (Automatik)"),
    ("sunrise", "Sonnenaufgang"), ("goldenhour End", "Ende der goldenen Stunde"),
    ("lightsensor", "Helligkeitssensor"), ("manual-only", "Nur manuell"),
]
TYPE_DOWN = [
    ("living", "Wohnbereich"), ("living-auto", "Wohnbereich (Automatik)"),
    ("sleep", "Schlafbereich"), ("sleep-auto", "Schlafbereich (Automatik)"),
    ("children", "Kinderbereich"), ("children-auto", "Kinderbereich (Automatik)"),
    ("sunset", "Sonnenuntergang"), ("goldenhour", "Goldene Stunde"),
    ("elevation", "Sonnenhöhe"), ("lightsensor", "Helligkeitssensor"), ("manual-only", "Nur manuell"),
]
SUN_TYPES = [
    ("off", "Aus"),
    ("in- & outside temperature and direction", "Innen- und Außentemperatur und Richtung"),
    ("in- & outside temperature", "Innen- und Außentemperatur"),
    ("outside temperature and direction", "Außentemperatur und Richtung"),
    ("only direction", "Nur Richtung"),
    ("only outside temperature", "Nur Außentemperatur"),
    ("only inside temperature", "Nur Innentemperatur"),
]
CONTACT_STATES = [
    ("none", "Kein Kontakt"), ("false", "Kontakt: aus (false)"), ("true", "Kontakt: an (true)"),
    ("0", "Griff: geschlossen (0)"), ("1", "Griff: gekippt (1)"), ("2", "Griff: offen (2)"),
]
TILTED_STATES = [("none", "Nicht genutzt"), ("1", "Griff: gekippt (1)"), ("2", "Griff: offen (2)"),
                 ("true", "Kontakt: an (true)"), ("false", "Kontakt: aus (false)")]

SHUTTER_MAIN: list[Field] = [
    _text("shutterName"),
    _entity("name", ["cover"]),
    _bool("enabled"),
    _select("typeUp", TYPE_UP),
    _select("typeDown", TYPE_DOWN),
    _num("heightUp", 0, 100, "%"),
    _num("heightDown", 0, 100, "%"),
]
SHUTTER_SECTIONS: dict[str, list[Field]] = {
    "window": [
        _entity("triggerID", CONTACT_DOMAINS),
        _select("triggerState", CONTACT_STATES, custom=True),
        _select("triggerStateTilted", TILTED_STATES, custom=True),
        _num("triggerDrive", 0, 100, "%"),
        _num("triggerDriveTildet", 0, 100, "%"),
        _select("triggerChange", [("off", "Aus"), ("onlyUp", "Nur hoch"), ("onlyDown", "Nur runter"),
                                  ("upDown", "Hoch und runter")]),
        _select("autoDrive", [("off", "Bei offenem Fenster nicht fahren"), ("onlyUp", "Nur hochfahren"),
                              ("onlyDown", "Nur runterfahren")]),
        _bool("driveAfterClose"),
        _bool("useOpenWindowLevel"),
        _bool("ignoreTriggerAutoState"),
        _num("trigDelyUp", 0, 600, "s"),
        _num("trigDelyDown", 0, 600, "s"),
    ],
    "sun": [
        _select("type", SUN_TYPES),
        _num("heightDownSun", 0, 100, "%"),
        _num("direction", 0, 360, "°"),
        _num("directionRange", 0, 180, "°"),
        _entity("tempSensor", NUMBER_DOMAINS),
        _num("tempInside", -20, 50, "°C", 0.5),
        _num("hysteresisInside", 0, 100, "%"),
        _entity("outsideTempSensor", NUMBER_DOMAINS),
        _num("tempOutside", -20, 50, "°C", 0.5),
        _num("hysteresisOutside", 0, 100, "%"),
        _entity("lightSensor", NUMBER_DOMAINS),
        _num("valueLight", 0, 200000, "lx"),
        _num("hysteresisLight", 0, 100, "%"),
        _num("sunProtectEndDely", 0, 240, "min"),
        _bool("KeepSunProtect"),
        _bool("heatProtection"),
        _num("tempHeatProtection", 0, 60, "°C", 0.5),
    ],
    "extras": [
        _bool("betweenPosition"),
        _num("betweenPositionLevel", 0, 100, "%"),
        _bool("LateDown"),
        _bool("inSummerNotDown"),
        _bool("useXmasLevel"),
        _num("XmasLevel", 0, 100, "%"),
        _num("elevation", -20, 90, "°"),
        _num("lightValueDown", 0, 200000, "lx"),
        _num("lightValueUp", 0, 200000, "lx"),
        _bool("enableAlarmWind1"),
        _bool("enableAlarmWind2"),
        _bool("enableAlarmRain"),
        _bool("enableAlarmFrost"),
        _bool("enableAlarmFire"),
    ],
}


def _as_float(value: Any) -> float | None:
    try:
        return float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None


def _as_time(value: Any) -> str | None:
    parts = str(value or "").split(":")
    if len(parts) < 2 or not all(p.isdigit() for p in parts[:2]):
        return None
    return f"{int(parts[0]):02d}:{int(parts[1]):02d}:00"


def _marker(key: str, kind: str, opts: dict[str, Any], value: Any) -> tuple[Any, Any]:
    """Schema key and selector of one field, with the current value as default."""
    if kind == "bool":
        return vol.Optional(key, default=value is True or value == "true"), selector.BooleanSelector()
    if kind == "time":
        current = _as_time(value)
        marker = vol.Optional(key, description={"suggested_value": current}) if current else vol.Optional(key)
        return marker, selector.TimeSelector()
    if kind == "num":
        current = _as_float(value)
        marker = vol.Optional(key, description={"suggested_value": current}) if current is not None else vol.Optional(key)
        config = selector.NumberSelectorConfig(
            min=opts["min"], max=opts["max"], step=opts["step"], mode=selector.NumberSelectorMode.BOX,
            unit_of_measurement=opts["unit"],
        )
        return marker, selector.NumberSelector(config)
    if kind == "entity":
        marker = vol.Optional(key, description={"suggested_value": value}) if value else vol.Optional(key)
        return marker, selector.EntitySelector(selector.EntitySelectorConfig(domain=opts["domains"]))
    if kind == "select":
        options = [selector.SelectOptionDict(value=v, label=label) for v, label in opts["options"]]
        current = None if value is None else str(value)
        if isinstance(value, bool):
            current = "true" if value else "false"
        if current is not None and current not in {v for v, _ in opts["options"]}:
            if not opts["custom"]:
                current = None
        marker = vol.Optional(key, description={"suggested_value": current}) if current else vol.Optional(key)
        return marker, selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=options, mode=selector.SelectSelectorMode.DROPDOWN, custom_value=opts["custom"]
            )
        )
    marker = vol.Optional(key, description={"suggested_value": value}) if value not in (None, "") else vol.Optional(key)
    return marker, selector.TextSelector()


def build_schema(fields: list[Field], values: dict[str, Any], defaults: dict[str, Any]) -> dict[Any, Any]:
    schema: dict[Any, Any] = {}
    for key, kind, opts in fields:
        value = values.get(key)
        if value is None or value == "":
            value = defaults.get(key)
        marker, sel = _marker(key, kind, opts, value)
        schema[marker] = sel
    return schema


def _store(kind: str, value: Any) -> Any:
    """Value as the adapter stores it."""
    if kind == "bool":
        return bool(value)
    if value is None or value == "":
        return ""
    if kind == "time":
        return str(value)[:5]
    if kind == "num":
        number = float(value)
        return str(int(number)) if number == int(number) else str(number)
    return value


def read_input(fields: list[Field], user_input: dict[str, Any]) -> dict[str, Any]:
    """Convert the answers of a form; a field left empty becomes ""."""
    return {key: _store(kind, user_input.get(key)) for key, kind, _ in fields}


def global_schema(fields: list[Field], config: dict[str, Any]) -> vol.Schema:
    return vol.Schema(build_schema(fields, config, GLOBAL_DEFAULTS))


def shutter_schema(row: dict[str, Any], is_new: bool) -> vol.Schema:
    defaults = {**SHUTTER_DEFAULTS, "triggerDriveTildet": ""}
    schema = build_schema(SHUTTER_MAIN, row, defaults)
    for name, fields in SHUTTER_SECTIONS.items():
        schema[vol.Required(name)] = section(
            vol.Schema(build_schema(fields, row, defaults)), {"collapsed": name == "extras"}
        )
    if not is_new:
        schema[vol.Optional("delete", default=False)] = selector.BooleanSelector()
    return vol.Schema(schema)


def read_shutter(user_input: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
    """The edited shutter row: keys the form does not know are kept."""
    result = dict(row)
    result.update(read_input(SHUTTER_MAIN, user_input))
    for name, fields in SHUTTER_SECTIONS.items():
        result.update(read_input(fields, user_input.get(name) or {}))
    if result.get("triggerDriveTildet") == "":
        result["triggerDriveTildet"] = result.get("triggerDrive", "")
    if not result.get("shutterName"):
        result["shutterName"] = result.get("name", "")
    return result
