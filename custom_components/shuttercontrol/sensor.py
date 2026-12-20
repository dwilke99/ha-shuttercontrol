"""Sensors of shuttercontrol: shutters.autoState/autoLevel and info.*."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.const import DEGREE, PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import ShutterControlConfigEntry
from .engine import Engine
from .entity import ShutterControlEntity

STATE_NAMES = {
    "none": "Kein Status",
    "up": "Geöffnet",
    "down": "Geschlossen",
    "middle": "Zwischenposition",
    "Xmas": "Weihnachtsposition",
    "sunProtect": "Sonnenschutz",
    "manu_sunProtect": "Sonnenschutz (manuell)",
    "OpenInSunProtect": "Fenster offen im Sonnenschutz",
    "Manu_Mode": "Manueller Modus",
    "triggered": "Fenster offen",
    "triggered_Tilted": "Fenster gekippt",
    "wind1": "Windalarm 1",
    "wind2": "Windalarm 2",
    "rain": "Regenalarm",
    "frost": "Frostalarm",
    "fire": "Feueralarm",
}


def _time(area: str, kind: str) -> Callable[[Engine], Any]:
    return lambda e: (getattr(e.times, kind)[area] if e.times else None)


INFO: dict[str, tuple[str, str, Callable[[Engine], Any]]] = {
    "upTimeLiving": ("Hochfahrzeit Wohnbereich", "mdi:sofa", _time("Living", "up")),
    "downTimeLiving": ("Runterfahrzeit Wohnbereich", "mdi:sofa", _time("Living", "down")),
    "upTimeSleep": ("Hochfahrzeit Schlafbereich", "mdi:bed", _time("Sleep", "up")),
    "downTimeSleep": ("Runterfahrzeit Schlafbereich", "mdi:bed", _time("Sleep", "down")),
    "upTimeChildren": ("Hochfahrzeit Kinderbereich", "mdi:teddy-bear", _time("Children", "up")),
    "downTimeChildren": ("Runterfahrzeit Kinderbereich", "mdi:teddy-bear", _time("Children", "down")),
    "Sunrise": ("Sonnenaufgang", "mdi:weather-sunset-up", lambda e: e.times.sunrise_raw if e.times else None),
    "Sunset": ("Sonnenuntergang", "mdi:weather-sunset-down", lambda e: e.times.sunset_raw if e.times else None),
    "GoldenHour": ("Goldene Stunde", "mdi:weather-sunset", lambda e: e.times.golden_hour_raw if e.times else None),
    "GoldenHourEnd": ("Ende goldene Stunde", "mdi:weather-sunset", lambda e: e.times.golden_hour_end_raw if e.times else None),
}


async def async_setup_entry(
    hass: HomeAssistant, entry: ShutterControlConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    manager = entry.runtime_data
    entities: list[SensorEntity] = [InfoSensor(manager, key) for key in INFO]
    entities += [SunSensor(manager, "azimuth"), SunSensor(manager, "elevation"), LastDriveSensor(manager)]
    for shutter in manager.engine.shutters:
        entities += [StatusSensor(manager, shutter), LevelSensor(manager, shutter)]
    async_add_entities(entities)


class InfoSensor(ShutterControlEntity, SensorEntity):
    """info.upTimeLiving, info.Sunrise, ..."""

    def __init__(self, manager, key: str) -> None:
        super().__init__(manager, f"info_{key}")
        self._attr_name, self._attr_icon, self._getter = INFO[key]

    @property
    def native_value(self) -> Any:
        return self._getter(self.engine)


class SunSensor(ShutterControlEntity, SensorEntity):
    """info.Azimut / info.Elevation."""

    _attr_native_unit_of_measurement = DEGREE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, manager, key: str) -> None:
        super().__init__(manager, f"info_{key}")
        self._key = key
        self._attr_name = "Sonnenazimut" if key == "azimuth" else "Sonnenhöhe"
        self._attr_icon = "mdi:compass" if key == "azimuth" else "mdi:angle-acute"

    @property
    def native_value(self) -> float | None:
        return getattr(self.engine, self._key)


class LastDriveSensor(ShutterControlEntity, SensorEntity):
    """The last drives (with the reason), also in the Probelauf."""

    _attr_name = "Letzte Fahrt"
    _attr_icon = "mdi:history"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, manager) -> None:
        super().__init__(manager, "last_drive")

    @property
    def native_value(self) -> str | None:
        if not self.engine.last_drives:
            return None
        d = self.engine.last_drives[0]
        prefix = "Probe: " if d["dry_run"] else ""
        return f"{prefix}{d['shutter']} → {d['position']:g} % ({d['reason']})"[:255]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"fahrten": self.engine.last_drives[:20], "zeitplan": dict(sorted(self.manager.schedule.items()))}


class StatusSensor(ShutterControlEntity, SensorEntity):
    """shutters.autoState: the state of a shutter as shuttercontrol sees it."""

    _attr_icon = "mdi:window-shutter-auto"

    def __init__(self, manager, shutter) -> None:
        super().__init__(manager, "status", shutter)
        self._attr_name = "Status"

    @property
    def native_value(self) -> str:
        return str(self.shutter.currentAction)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        sh = self.shutter
        return {
            "beschreibung": STATE_NAMES.get(str(sh.currentAction), str(sh.currentAction)),
            "rollladen": sh.entity,
            "sollposition": sh.currentHeight,
            "triggerAction": sh.triggerAction,
            "triggerHeight": sh.triggerHeight,
            "alarmTriggerAction": sh.alarmTriggerAction,
            "alarmTriggerLevel": sh.alarmTriggerLevel,
            "lastAutoAction": sh.lastAutoAction,
            "firstCompleteUp": sh.firstCompleteUp,
            "typeUp": sh.c("typeUp"),
            "typeDown": sh.c("typeDown"),
            "sonnenschutz": sh.c("type"),
        }


class LevelSensor(ShutterControlEntity, SensorEntity):
    """shutters.autoLevel: the position the automation set."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_icon = "mdi:arrow-up-down"

    def __init__(self, manager, shutter) -> None:
        super().__init__(manager, "level", shutter)
        self._attr_name = "Sollposition"

    @property
    def native_value(self) -> float | None:
        try:
            return float(self.shutter.currentHeight)
        except (TypeError, ValueError):
            return None
