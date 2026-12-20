"""Test helpers: a fake platform with a simulated clock, no Home Assistant needed."""
from __future__ import annotations

import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components" / "shuttercontrol"))

from engine.platform import normalize_value  # noqa: E402
from engine.timecalc import SunTimes  # noqa: E402


class FakePlatform:
    """Covers and states in dicts; sleeping only advances nothing (time is set by the test)."""

    def __init__(self, now: datetime) -> None:
        self.clock = now
        self.positions: dict[str, float] = {}
        self.states: dict[str, str] = {}
        self.drives: list[tuple[str, float, str]] = []
        self.jobs: dict[str, tuple[str, Any]] = {}
        self.calls: dict[str, tuple[float, Any]] = {}
        self.sun = SunTimes(sunrise="06:00", sunset="20:00", golden_hour="19:30", golden_hour_end="06:30")
        self.azimuth_elevation = (180.0, 40.0)

    def now(self) -> datetime:
        return self.clock

    async def sleep(self, seconds: float) -> None:
        return None

    def position(self, entity_id: str) -> float | None:
        return self.positions.get(entity_id)

    def last_changed(self, entity_id: str) -> datetime | None:
        return None

    def value(self, entity_id: str) -> str | None:
        return normalize_value(self.states.get(entity_id))

    def number(self, entity_id: str) -> float | None:
        try:
            return float(self.states[entity_id])
        except (KeyError, ValueError):
            return None

    async def set_position(self, entity_id: str, position: float, reason: str) -> None:
        self.drives.append((entity_id, position, reason))
        self.positions[entity_id] = position

    def schedule_daily(self, name: str, time: str, job: Any) -> None:
        self.jobs[name] = (time, job)

    def cancel(self, name: str) -> None:
        self.jobs.pop(name, None)

    def call_later(self, name: str, seconds: float, job: Any) -> None:
        self.calls[name] = (seconds, job)

    def cancel_call(self, name: str) -> None:
        self.calls.pop(name, None)

    def sun_times(self, day: date) -> SunTimes:
        return self.sun

    def sun_position(self) -> tuple[float, float]:
        return self.azimuth_elevation

    def spawn(self, job: Any) -> None:
        import asyncio

        asyncio.get_event_loop().create_task(job)

    def notify(self) -> None:
        return None


def shutter(**overrides: Any) -> dict[str, Any]:
    row = {
        "enabled": True,
        "name": "cover.test",
        "shutterName": "Test",
        "typeUp": "living",
        "typeDown": "living",
        "heightUp": "100",
        "heightDown": "0",
        "heightDownSun": "40",
        "triggerID": "",
        "triggerState": "false",
        "triggerStateTilted": "none",
        "triggerDrive": "25",
        "triggerChange": "off",
        "autoDrive": "off",
        "type": "off",
    }
    row.update(overrides)
    return row


@pytest.fixture
def platform() -> FakePlatform:
    # Wednesday
    return FakePlatform(datetime(2026, 6, 17, 7, 0))
