"""Shuttercontrol: ioBroker.shuttercontrol for Home Assistant."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import PLATFORMS
from .manager import ShutterControlManager

type ShutterControlConfigEntry = ConfigEntry[ShutterControlManager]


async def async_setup_entry(hass: HomeAssistant, entry: ShutterControlConfigEntry) -> bool:
    """Set up shuttercontrol from a config entry."""
    manager = ShutterControlManager(hass, entry)
    entry.runtime_data = manager
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await manager.async_start()
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ShutterControlConfigEntry) -> bool:
    """Unload a config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_stop()
    return unloaded


async def _async_reload(hass: HomeAssistant, entry: ShutterControlConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
