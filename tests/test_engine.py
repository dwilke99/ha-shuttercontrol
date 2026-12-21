import asyncio

from engine import Engine
from conftest import shutter


def run(coro):
    return asyncio.run(coro)


def engine(platform, rows, **cfg):
    config = {"events": rows, "dryRun": False, "driveDelayUpLiving": "0", "currentShutterState": False}
    config.update(cfg)
    eng = Engine(platform, config)
    run(eng.start())
    return eng


def test_start_schedules_area_jobs(platform):
    eng = engine(platform, [shutter()])
    assert "shutterUpLiving" in platform.jobs
    assert "shutterDownComplete" in platform.jobs
    assert eng.times is not None


def test_area_up_and_down(platform):
    platform.positions["cover.test"] = 0
    eng = engine(platform, [shutter()])
    run(eng.area_up("Living"))
    assert platform.drives[-1][:2] == ("cover.test", 100)
    run(eng.area_down("Living"))
    assert platform.positions["cover.test"] == 0


def test_auto_area_needs_control_switch(platform):
    platform.positions["cover.test"] = 0
    eng = engine(platform, [shutter(typeUp="living-auto", typeDown="living-auto")])
    run(eng.area_up("Living"))
    assert platform.drives == []
    run(eng.set_control("autoLiving", True))
    run(eng.area_up("Living"))
    assert platform.positions["cover.test"] == 100


def test_switch_auto_up_off_blocks_drive(platform):
    platform.positions["cover.test"] = 0
    eng = engine(platform, [shutter()])
    eng.shutters[0].auto_up = False
    run(eng.area_up("Living"))
    assert platform.drives == []


def test_open_window_blocks_down_and_ventilation(platform):
    platform.positions["cover.test"] = 100
    platform.states["binary_sensor.fenster"] = "on"
    eng = engine(platform, [shutter(triggerID="binary_sensor.fenster", driveAfterClose=True)])
    run(eng.area_down("Living"))
    # with an open window the shutter does not close (autoDrive off)
    assert all(d[1] != 0 for d in platform.drives)
    # window is closed again: with driveAfterClose the shutter catches up
    platform.states["binary_sensor.fenster"] = "off"
    run(eng.trigger_changed("binary_sensor.fenster"))
    assert platform.positions["cover.test"] == 0


def test_window_open_drives_ventilation_height(platform):
    platform.positions["cover.test"] = 0
    eng = engine(platform, [shutter(triggerID="binary_sensor.fenster", triggerChange="upDown")])
    sh = eng.shutters[0]
    sh.currentAction = "down"
    sh.currentHeight = 0
    platform.states["binary_sensor.fenster"] = "on"
    run(eng.trigger_changed("binary_sensor.fenster"))
    assert platform.positions["cover.test"] == 25


def test_handle_maps_to_contact_config(platform):
    """A configured contact (closed = false) replaced by a window handle (closed/tilted/open)."""
    platform.states["sensor.griff"] = "closed"
    eng = engine(platform, [shutter(triggerID="sensor.griff")])
    current, must, _ = eng.window(eng.shutters[0])
    assert current == must == "false"
    platform.states["sensor.griff"] = "tilted"
    assert eng.window(eng.shutters[0])[0] == "true"


def test_manual_mode_detection(platform):
    platform.positions["cover.test"] = 0
    eng = engine(platform, [shutter()])
    sh = eng.shutters[0]
    sh.currentAction, sh.currentHeight, sh.oldHeight = "down", 0, 0
    platform.positions["cover.test"] = 55
    run(eng.position_changed("cover.test"))
    assert sh.currentAction == "Manu_Mode"


def test_buttons(platform):
    platform.positions["cover.test"] = 100
    eng = engine(platform, [shutter()])
    run(eng.button("closeAll"))
    assert platform.positions["cover.test"] == 0
    run(eng.button("sunProtect"))
    assert platform.positions["cover.test"] == 40
    run(eng.button("openLiving"))
    assert platform.positions["cover.test"] == 100


def test_dry_run_does_not_drive(platform):
    platform.positions["cover.test"] = 100
    eng = engine(platform, [shutter()], dryRun=True)
    run(eng.button("closeAll"))
    assert platform.drives == []
    assert eng.last_drives[0]["dry_run"] is True
    assert eng.last_drives[0]["position"] == 0


def test_sun_protect_outside_temperature_and_direction(platform):
    platform.positions["cover.test"] = 100
    platform.states["sensor.aussen"] = "28"
    platform.azimuth_elevation = (180.0, 45.0)
    eng = engine(
        platform,
        [shutter(type="outside temperature and direction", outsideTempSensor="sensor.aussen",
                 tempOutside="22", direction="180", directionRange="45")],
    )
    sh = eng.shutters[0]
    sh.currentAction, sh.currentHeight = "up", 100
    eng.calc_sun_pos()
    run(eng.sun_protect())
    assert platform.positions["cover.test"] == 40
    assert sh.currentAction == "sunProtect"
    # sun leaves the window: back up
    platform.azimuth_elevation = (300.0, 30.0)
    eng.calc_sun_pos()
    run(eng.sun_protect())
    assert platform.positions["cover.test"] == 100


def test_runtime_survives_restart(platform):
    eng = engine(platform, [shutter()])
    eng.shutters[0].currentAction = "sunProtect"
    eng.shutters[0].auto_sun = False
    dump = eng.state_dump()
    eng2 = Engine(platform, {"events": [shutter()]})
    run(eng2.start(dump))
    assert eng2.shutters[0].currentAction == "sunProtect"
    assert eng2.shutters[0].auto_sun is False


def test_window_open_waits_for_unavailable_cover(platform):
    """Lockout protection: the actor is unavailable for a moment when the door opens."""
    eng = engine(platform, [shutter(triggerID="sensor.griff", triggerState="0", triggerDrive="100",
                                    triggerChange="onlyUp")])
    platform.states["sensor.griff"] = "open"
    calls = {"n": 0}
    real_sleep = platform.sleep

    async def sleep(seconds):
        calls["n"] += 1
        if calls["n"] == 3:
            platform.positions["cover.test"] = 60  # available again
        await real_sleep(seconds)

    platform.sleep = sleep
    run(eng.trigger_changed("sensor.griff"))
    assert platform.positions["cover.test"] == 100


def test_start_adopts_reported_position(platform):
    platform.positions["cover.test"] = 40
    eng = engine(platform, [shutter()])
    sh = eng.shutters[0]
    assert sh.currentHeight == 40
    assert sh.oldHeight == 40
    assert sh.triggerHeight == 40


def test_first_report_after_unavailable_start_is_not_manual(platform):
    eng = engine(platform, [shutter()])
    sh = eng.shutters[0]
    assert sh.currentHeight is None
    platform.positions["cover.test"] = 60
    run(eng.position_changed("cover.test"))
    assert sh.currentHeight == 60
    assert sh.triggerAction != "Manu_Mode"


def _window_shutter(platform, **extra):
    eng = engine(platform, [shutter(triggerID="sensor.griff", triggerState="0", triggerDrive="100",
                                    triggerChange="onlyUp", **extra)])
    platform.positions["cover.test"] = 0
    eng.shutters[0].auto_up = False
    platform.states["sensor.griff"] = "open"
    return eng


def test_window_needs_auto_up_switch(platform):
    eng = _window_shutter(platform)
    run(eng.trigger_changed("sensor.griff"))
    assert platform.positions["cover.test"] == 0


def test_ignore_trigger_auto_state(platform):
    eng = _window_shutter(platform, ignoreTriggerAutoState=True)
    run(eng.trigger_changed("sensor.griff"))
    assert platform.positions["cover.test"] == 100
