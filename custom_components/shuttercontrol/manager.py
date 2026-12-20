"""Glue between the shuttercontrol engine and Home Assistant."""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import date, datetime, timedelta
from typing import Any

from astral import LocationInfo, SunDirection
from astral.location import Location

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_change,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import CONF_CONFIG, DOMAIN, SIGNAL_UPDATE, STORAGE_VERSION
from .engine import Engine, normalize_value
from .engine.engine import TOMORROW_PREFIX
from .engine.timecalc import SunTimes, hhmm

_LOGGER = logging.getLogger(__name__)


class HomeAssistantPlatform:
    """Implements the engine's Platform interface with Home Assistant."""

    def __init__(self, hass: HomeAssistant, manager: ShutterControlManager) -> None:
        self.hass = hass
        self.manager = manager
        self._daily: dict[str, CALLBACK_TYPE] = {}
        self._later: dict[str, CALLBACK_TYPE] = {}
        # tomorrow's state of the holiday entities, see ShutterControlManager._refresh_tomorrow
        self.tomorrow: dict[str, str | None] = {}
        self._location_cache: tuple[tuple, Location] | None = None

    def now(self) -> datetime:
        return dt_util.now()

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(max(seconds, 0))

    def position(self, entity_id: str) -> float | None:
        state = self.hass.states.get(entity_id) if entity_id else None
        if state is None:
            return None
        value = state.attributes.get("current_position")
        if value is None:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    def last_changed(self, entity_id: str) -> datetime | None:
        state = self.hass.states.get(entity_id) if entity_id else None
        return state.last_updated if state else None

    def value(self, entity_id: str) -> str | None:
        if entity_id and entity_id.startswith(TOMORROW_PREFIX):
            return self.tomorrow.get(entity_id[len(TOMORROW_PREFIX):])
        state = self.hass.states.get(entity_id) if entity_id else None
        return normalize_value(state.state) if state else None

    def number(self, entity_id: str) -> float | None:
        state = self.hass.states.get(entity_id) if entity_id else None
        if state is None:
            return None
        try:
            return float(state.state)
        except (TypeError, ValueError):
            return None

    async def set_position(self, entity_id: str, position: float, reason: str) -> None:
        await self.hass.services.async_call(
            "cover",
            "set_cover_position",
            {"entity_id": entity_id, "position": int(round(position))},
            blocking=False,
        )

    def schedule_daily(self, name: str, time: str, job: Callable[[], Awaitable[None]]) -> None:
        self.cancel(name)
        try:
            hour, minute = (int(x) for x in str(time).split(":")[:2])
        except (TypeError, ValueError):
            _LOGGER.warning("Ungültige Zeit für %s: %s", name, time)
            return

        @callback
        def _run(now: datetime) -> None:
            self.spawn(job())

        self._daily[name] = async_track_time_change(self.hass, _run, hour=hour, minute=minute, second=0)
        self.manager.schedule[name] = f"{hour:02d}:{minute:02d}"

    def cancel(self, name: str) -> None:
        unsub = self._daily.pop(name, None)
        if unsub:
            unsub()
        self.manager.schedule.pop(name, None)

    def call_later(self, name: str, seconds: float, job: Callable[[], Any]) -> None:
        self.cancel_call(name)

        @callback
        def _run(now: datetime) -> None:
            self._later.pop(name, None)
            result = job()
            if asyncio.iscoroutine(result):
                self.spawn(result)

        self._later[name] = async_call_later(self.hass, max(seconds, 0), _run)

    def cancel_call(self, name: str) -> None:
        unsub = self._later.pop(name, None)
        if unsub:
            unsub()

    def _location(self) -> tuple[Location, float]:
        """Astral location of the Home Assistant configuration (cached until it changes)."""
        config = self.hass.config
        info = ("", "", str(config.time_zone), config.latitude, config.longitude)
        if self._location_cache is None or self._location_cache[0] != info:
            self._location_cache = (info, Location(LocationInfo(*info)))
        return self._location_cache[1], config.elevation

    def sun_times(self, day: date) -> SunTimes:
        location, elevation = self._location()

        def at(func: Callable[[], datetime], fallback: str) -> str:
            try:
                return hhmm(dt_util.as_local(func()))
            except ValueError:  # the sun does not reach the elevation (polar regions)
                return fallback

        return SunTimes(
            sunrise=at(lambda: location.sunrise(day, local=False, observer_elevation=elevation), "07:00"),
            sunset=at(lambda: location.sunset(day, local=False, observer_elevation=elevation), "19:00"),
            golden_hour=at(
                lambda: location.time_at_elevation(6, day, SunDirection.SETTING, local=False),
                "18:00",
            ),
            golden_hour_end=at(
                lambda: location.time_at_elevation(6, day, SunDirection.RISING, local=False),
                "08:00",
            ),
        )

    def sun_position(self) -> tuple[float, float]:
        location, elevation = self._location()
        now = dt_util.utcnow()
        return (
            float(location.solar_azimuth(now, elevation)),
            float(location.solar_elevation(now, elevation)),
        )

    def spawn(self, job: Awaitable[None]) -> None:
        self.manager.entry.async_create_background_task(self.hass, job, "shuttercontrol")

    def notify(self) -> None:
        self.manager.notify()

    def unload(self) -> None:
        for name in list(self._daily):
            self.cancel(name)
        for name in list(self._later):
            self.cancel_call(name)


class ShutterControlManager:
    """Owns the engine of one config entry."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.schedule: dict[str, str] = {}
        self.platform = HomeAssistantPlatform(hass, self)
        self.engine = Engine(self.platform, entry.data.get(CONF_CONFIG, {}))
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}")
        self._unsubs: list[CALLBACK_TYPE] = []
        self.signal = SIGNAL_UPDATE.format(entry.entry_id)

    async def async_start(self) -> None:
        restored = await self._store.async_load() or {}
        await self._refresh_tomorrow()
        await self.engine.start(restored)
        self._unsubs.append(
            async_track_time_interval(self.hass, self._tomorrow_tick, timedelta(minutes=30))
        )
        self._unsubs.append(
            async_track_time_change(self.hass, self._tomorrow_tick, hour=0, minute=0, second=30)
        )
        if not self.hass.is_running:
            # calendars and workday sensors may not be loaded yet
            self.entry.async_on_unload(
                self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, self._tomorrow_tick)
            )
        watch = self.engine.entities_to_watch()
        if watch["covers"]:
            self._unsubs.append(
                async_track_state_change_event(self.hass, list(watch["covers"]), self._cover_changed)
            )
        if watch["triggers"]:
            self._unsubs.append(
                async_track_state_change_event(self.hass, list(watch["triggers"]), self._trigger_changed)
            )
        if watch["sensors"]:
            self._unsubs.append(
                async_track_state_change_event(self.hass, list(watch["sensors"]), self._sensor_changed)
            )
        if watch["global"]:
            self._unsubs.append(
                async_track_state_change_event(self.hass, list(watch["global"]), self._global_changed)
            )
        self._unsubs.append(
            async_track_time_interval(self.hass, self._sun_tick, timedelta(minutes=5))
        )

    async def async_stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        self.platform.unload()
        await self._store.async_save(self.engine.state_dump())

    async def _tomorrow_state(self, entity_id: str) -> str | None:
        """Is the holiday entity on tomorrow? Known for calendars and workday sensors."""
        tomorrow = dt_util.start_of_local_day() + timedelta(days=1)
        try:
            if entity_id.startswith("calendar."):
                response = await self.hass.services.async_call(
                    "calendar", "get_events",
                    {"entity_id": entity_id, "start_date_time": tomorrow.isoformat(),
                     "end_date_time": (tomorrow + timedelta(days=1) - timedelta(seconds=1)).isoformat()},
                    blocking=True, return_response=True,
                )
                events = (response or {}).get(entity_id, {}).get("events")
                return None if events is None else ("true" if events else "false")
            entry = er.async_get(self.hass).async_get(entity_id)
            if entry is not None and entry.platform == "workday":
                response = await self.hass.services.async_call(
                    "workday", "check_date",
                    {"entity_id": entity_id, "check_date": tomorrow.date().isoformat()},
                    blocking=True, return_response=True,
                )
                workday = (response or {}).get(entity_id, {}).get("workday")
                return None if workday is None else ("true" if workday else "false")
        except Exception as err:  # noqa: BLE001 - the entity may not be ready yet
            _LOGGER.debug("No state for tomorrow from %s: %s", entity_id, err)
        return None

    async def _refresh_tomorrow(self) -> bool:
        """Read tomorrow's holiday states; True when one changed."""
        changed = False
        for entity_id in set(self.engine.holiday_entities().values()):
            value = await self._tomorrow_state(entity_id)
            if self.platform.tomorrow.get(entity_id) != value:
                self.platform.tomorrow[entity_id] = value
                changed = True
        return changed

    @callback
    def _tomorrow_tick(self, _now: Any = None) -> None:
        async def refresh() -> None:
            if await self._refresh_tomorrow():
                await self.engine.holidays_changed()

        self.platform.spawn(refresh())

    @callback
    def notify(self) -> None:
        self._store.async_delay_save(self.engine.state_dump, 5)
        async_dispatcher_send(self.hass, self.signal)

    @callback
    def _sun_tick(self, now: datetime) -> None:
        self.platform.spawn(self.engine.sun_pos_tick())

    @callback
    def _cover_changed(self, event: Event[EventStateChangedData]) -> None:
        old, new = event.data["old_state"], event.data["new_state"]
        if new is None or new.state in ("opening", "closing", "unavailable", "unknown"):
            return
        old_pos = old.attributes.get("current_position") if old else None
        new_pos = new.attributes.get("current_position")
        if new_pos is None or (old_pos == new_pos and old is not None and old.state not in ("opening", "closing")):
            return
        self.platform.spawn(self.engine.position_changed(new.entity_id))

    @callback
    def _trigger_changed(self, event: Event[EventStateChangedData]) -> None:
        old, new = event.data["old_state"], event.data["new_state"]
        if new is None or (old is not None and old.state == new.state):
            return
        if new.state in ("unavailable", "unknown"):
            return
        self.platform.spawn(self.engine.trigger_changed(new.entity_id))

    @callback
    def _sensor_changed(self, event: Event[EventStateChangedData]) -> None:
        old, new = event.data["old_state"], event.data["new_state"]
        if new is None or (old is not None and old.state == new.state):
            return
        self.platform.spawn(self.engine.sensor_changed(new.entity_id))

    @callback
    def _global_changed(self, event: Event[EventStateChangedData]) -> None:
        old, new = event.data["old_state"], event.data["new_state"]
        if new is None or (old is not None and old.state == new.state):
            return
        if new.state in ("unavailable", "unknown"):
            return
        self.platform.spawn(self.engine.external_changed(new.entity_id))
