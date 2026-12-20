"""Base entities of shuttercontrol."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .engine import Shutter
from .manager import ShutterControlManager


class ShutterControlEntity(Entity):
    """Entity that updates when the engine reports a change."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, manager: ShutterControlManager, key: str, shutter: Shutter | None = None) -> None:
        self.manager = manager
        self.engine = manager.engine
        self.shutter = shutter
        entry_id = manager.entry.entry_id
        if shutter is None:
            self._attr_unique_id = f"{entry_id}_{key}"
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, entry_id)},
                name="Shuttercontrol",
                manufacturer="ha-shuttercontrol",
                model="Steuerung",
            )
        else:
            self._attr_unique_id = f"{entry_id}_{shutter.key}_{key}"
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, f"{entry_id}_{shutter.key}")},
                name=f"Shuttercontrol {shutter.name}",
                manufacturer="ha-shuttercontrol",
                model="Rollladen",
                via_device=(DOMAIN, entry_id),
            )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(self.hass, self.manager.signal, self.async_write_ha_state)
        )
