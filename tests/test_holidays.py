import asyncio

from engine import Engine
from engine.holidays import describe, holiday_candidates
from conftest import shutter

ENTITIES = [
    {"entity_id": "calendar.schulferien_bayern", "name": "Schulferien Bayern", "platform": "remote_calendar"},
    {"entity_id": "binary_sensor.ferien_sensor_batterie", "name": "Ferien Batterie", "platform": "x"},
    {"entity_id": "binary_sensor.workday_sensor", "name": "Workday Sensor", "platform": "workday"},
    {"entity_id": "calendar.workday_sensor_kalender", "name": "Workday Kalender", "platform": "workday"},
    {"entity_id": "calendar.feiertage", "name": "Feiertage", "platform": "holiday"},
    {"entity_id": "input_boolean.rollladen_urlaub", "name": "Urlaub", "platform": "input_boolean"},
    {"entity_id": "light.ferienhaus", "name": "Ferienhaus", "platform": "hue"},
]


def test_candidates():
    found = holiday_candidates(ENTITIES)
    assert [e["entity_id"] for e in found["school"]] == ["calendar.schulferien_bayern"]
    assert [e["entity_id"] for e in found["public"]] == ["calendar.feiertage", "binary_sensor.workday_sensor"]
    assert found["public"][1]["inverted"] is True
    assert "calendar.feiertage" in describe(found["public"], "-")
    assert describe([], "keine") == "keine"


def make(platform, **cfg):
    config = {"events": [shutter()], "publicHolidays": True, "schoolfree": True}
    config.update(cfg)
    eng = Engine(platform, config)
    asyncio.run(eng.start())
    return eng


def test_inverted_workday_sensor(platform):
    platform.states["binary_sensor.workday"] = "off"
    eng = make(platform, publicHolidayTodayEntity="binary_sensor.workday", publicHolidayInverted=True)
    assert eng.public_holiday is True
    platform.states["binary_sensor.workday"] = "on"
    eng.read_external_states()
    assert eng.public_holiday is False
    # an unavailable sensor never counts as a holiday
    platform.states["binary_sensor.workday"] = "unavailable"
    eng.read_external_states()
    assert eng.public_holiday is False


def test_tomorrow_from_host(platform):
    """Without an entity for tomorrow the host derives it from today's entity."""
    platform.states["calendar.ferien"] = "off"
    platform.states["tomorrow:calendar.ferien"] = "on"
    eng = make(platform, schoolfreeTodayEntity="calendar.ferien", schoolfreeChildrenArea=True)
    assert eng.holiday_entities() == {"schoolfree": "calendar.ferien"}
    assert eng.schoolfree_today is False
    assert eng.schoolfree_tomorrow is True
    # the children's area uses the weekend time this evening (Wednesday)
    assert eng.times.down["Children"] == eng.config["WE_shutterDownChildren"] or eng.times.down["Children"] == eng.times.sunset


def test_own_tomorrow_entity_wins(platform):
    platform.states["binary_sensor.frei_morgen"] = "on"
    eng = make(platform, schoolfreeTodayEntity="calendar.ferien", schoolfreeTomorrowEntity="binary_sensor.frei_morgen")
    assert eng.holiday_entities() == {}
    assert eng.schoolfree_tomorrow is True
