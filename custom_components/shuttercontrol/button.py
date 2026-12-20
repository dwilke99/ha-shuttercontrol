"""Buttons of shuttercontrol (control.openAll, closeLiving, sunProtect, autoAll, ...)."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import ShutterControlConfigEntry
from .engine import BUTTONS
from .entity import ShutterControlEntity

NAMES = {
    "openAll": "Alle öffnen",
    "closeAll": "Alle schließen",
    "openLiving": "Wohnbereich öffnen",
    "closeLiving": "Wohnbereich schließen",
    "openSleep": "Schlafbereich öffnen",
    "closeSleep": "Schlafbereich schließen",
    "openChildren": "Kinderbereich öffnen",
    "closeChildren": "Kinderbereich schließen",
    "sunProtect": "Sonnenschutz alle",
    "sunProtectLiving": "Sonnenschutz Wohnbereich",
    "sunProtectSleep": "Sonnenschutz Schlafbereich",
    "sunProtectChildren": "Sonnenschutz Kinderbereich",
    "autoAll": "Alle auf Automatik",
}
ICONS = {"open": "mdi:window-shutter-open", "close": "mdi:window-shutter", "sunP": "mdi:sun-angle", "auto": "mdi:autorenew"}


async def async_setup_entry(
    hass: HomeAssistant, entry: ShutterControlConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    manager = entry.runtime_data
    async_add_entities(ControlButton(manager, key) for key in BUTTONS)


class ControlButton(ShutterControlEntity, ButtonEntity):
    """One of the control buttons."""

    def __init__(self, manager, key: str) -> None:
        super().__init__(manager, f"button_{key}")
        self._key = key
        self._attr_name = NAMES[key]
        self._attr_icon = ICONS.get(key[:5], ICONS.get(key[:4], "mdi:window-shutter-cog"))

    async def async_press(self) -> None:
        self.manager.platform.spawn(self.engine.button(self._key))
