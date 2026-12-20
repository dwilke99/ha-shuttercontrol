"""info.Xmas: the christmas period is active."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import ShutterControlConfigEntry
from .entity import ShutterControlEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ShutterControlConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([XmasPeriod(entry.runtime_data)])


class XmasPeriod(ShutterControlEntity, BinarySensorEntity):
    _attr_name = "Weihnachtszeit"
    _attr_icon = "mdi:pine-tree"

    def __init__(self, manager) -> None:
        super().__init__(manager, "info_xmas")

    @property
    def is_on(self) -> bool:
        return bool(self.engine.info.get("Xmas"))
