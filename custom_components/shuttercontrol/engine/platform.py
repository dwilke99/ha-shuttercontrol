"""Interface between the shuttercontrol engine and its host (Home Assistant or a test)."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import date, datetime
from typing import Protocol

from .timecalc import SunTimes


class Platform(Protocol):
    """What the engine needs from its host."""

    def now(self) -> datetime:
        """Current local time."""

    async def sleep(self, seconds: float) -> None:
        """Wait (the adapter's adapter.delay)."""

    def position(self, entity_id: str) -> float | None:
        """Current position of a cover, 0..100 (100 = open), None if unknown."""

    def last_changed(self, entity_id: str) -> datetime | None:
        """When the position of a cover last changed."""

    def value(self, entity_id: str) -> str | None:
        """State of a sensor as the adapter would see it (see normalize_value)."""

    def number(self, entity_id: str) -> float | None:
        """Numeric state of a sensor."""

    async def set_position(self, entity_id: str, position: float, reason: str) -> None:
        """Drive a cover to a position."""

    def schedule_daily(self, name: str, time: str, job: Callable[[], Awaitable[None]]) -> None:
        """Run job every day at "HH:MM"; a job with the same name is replaced."""

    def cancel(self, name: str) -> None:
        """Cancel a named daily job."""

    def call_later(self, name: str, seconds: float, job: Callable[[], Awaitable[None] | None]) -> None:
        """Run job once after some seconds; a pending call with the same name is replaced."""

    def cancel_call(self, name: str) -> None:
        """Cancel a pending call_later."""

    def sun_times(self, day: date) -> SunTimes:
        """Sun times of a day."""

    def sun_position(self) -> tuple[float, float]:
        """Current (azimuth, elevation) in degrees, azimuth from north."""

    def spawn(self, job: Awaitable[None]) -> None:
        """Run a coroutine in the background."""

    def notify(self) -> None:
        """Tell the host that states of the engine changed (update the entities)."""


TRUE_VALUES = {"on", "true", "1", "open", "home"}


def normalize_value(state: str | None) -> str | None:
    """Turn a Home Assistant state into the value the adapter compares as a string.

    Binary sensors report on/off, the adapter's window contacts true/false. Rotary handle
    sensors that report closed/tilted/open become 0/1/2 like the Homematic value.
    """
    if state is None or state in ("unknown", "unavailable"):
        return None
    lowered = state.lower()
    mapping = {
        "on": "true",
        "off": "false",
        "closed": "0",
        "tilted": "1",
        "open": "2",
    }
    return mapping.get(lowered, state)
