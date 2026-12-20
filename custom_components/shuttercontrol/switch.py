"""Switches of shuttercontrol: control.* and shutters.autoUp/autoDown/autoSun."""
from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import ShutterControlConfigEntry
from .entity import ShutterControlEntity

CONTROL = {
    "autoLiving": ("Automatik Wohnbereich", "mdi:sofa"),
    "autoSleep": ("Automatik Schlafbereich", "mdi:bed"),
    "autoChildren": ("Automatik Kinderbereich", "mdi:teddy-bear"),
    "Holiday": ("Feiertag / Urlaub", "mdi:beach"),
    "schoolfree": ("Schulfrei", "mdi:school"),
    "Xmas": ("Weihnachtsmodus", "mdi:pine-tree"),
}
SHUTTER = {
    "auto_up": ("Automatisch hoch", "mdi:arrow-up-box"),
    "auto_down": ("Automatisch runter", "mdi:arrow-down-box"),
    "auto_sun": ("Automatischer Sonnenschutz", "mdi:sun-angle"),
}


async def async_setup_entry(
    hass: HomeAssistant, entry: ShutterControlConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    manager = entry.runtime_data
    entities: list[SwitchEntity] = [ControlSwitch(manager, key) for key in CONTROL]
    entities.append(DryRunSwitch(manager))
    for shutter in manager.engine.shutters:
        entities.extend(ShutterSwitch(manager, shutter, key) for key in SHUTTER)
    async_add_entities(entities)


class ControlSwitch(ShutterControlEntity, SwitchEntity):
    """control.autoLiving, control.Holiday, ..."""

    def __init__(self, manager, key: str) -> None:
        super().__init__(manager, f"control_{key}")
        self._key = key
        self._attr_name, self._attr_icon = CONTROL[key]

    @property
    def is_on(self) -> bool:
        return self.engine.control[self._key]

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.engine.set_control(self._key, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.engine.set_control(self._key, False)


class DryRunSwitch(ShutterControlEntity, SwitchEntity):
    """Probelauf: decide and log, but do not drive."""

    _attr_name = "Probelauf (nur protokollieren)"
    _attr_icon = "mdi:test-tube"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, manager) -> None:
        super().__init__(manager, "dry_run")

    @property
    def is_on(self) -> bool:
        return self.engine.dry_run

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.engine.dry_run = True
        self.manager.notify()

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.engine.dry_run = False
        self.manager.notify()


class ShutterSwitch(ShutterControlEntity, SwitchEntity):
    """shutters.autoUp / autoDown / autoSun of one shutter."""

    def __init__(self, manager, shutter, key: str) -> None:
        super().__init__(manager, key, shutter)
        self._key = key
        self._attr_name, self._attr_icon = SHUTTER[key]

    @property
    def is_on(self) -> bool:
        return getattr(self.shutter, self._key)

    async def async_turn_on(self, **kwargs: Any) -> None:
        setattr(self.shutter, self._key, True)
        self.manager.notify()

    async def async_turn_off(self, **kwargs: Any) -> None:
        setattr(self.shutter, self._key, False)
        self.manager.notify()
