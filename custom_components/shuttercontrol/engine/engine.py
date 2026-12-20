"""The shuttercontrol engine: a port of ioBroker.shuttercontrol 3.0.2 to Python.

The engine keeps the adapter's data model (shutter rows with the adapter's keys and the
runtime values currentAction, currentHeight, triggerAction, triggerHeight, ...) and its
rules. Comments name the adapter file a part comes from, so behaviour can be compared.

It talks to its host only through the Platform interface, so it runs in Home Assistant and
in tests with a simulated clock.
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from .defaults import apply_global_defaults, apply_shutter_defaults
from .platform import Platform
from .timecalc import (
    AREAS,
    AREA_KEYS,
    DayFlags,
    DriveTimes,
    area_start_offsets,
    calc_drive_times,
    hhmm,
    in_period,
    js_day,
)

_LOGGER = logging.getLogger(__name__)

RUNTIME_KEYS = (
    "currentAction",
    "currentHeight",
    "triggerAction",
    "triggerHeight",
    "oldHeight",
    "firstCompleteUp",
    "alarmTriggerAction",
    "alarmTriggerLevel",
    "lastAutoAction",
)

ALARMS = ("alarmWind1", "alarmWind2", "alarmRain", "alarmFrost", "alarmFire")
ALARM_STATE = {
    "alarmWind1": "wind1",
    "alarmWind2": "wind2",
    "alarmRain": "rain",
    "alarmFrost": "frost",
    "alarmFire": "fire",
}

SUN_TYPES_INSIDE = {
    "in- & outside temperature",
    "in- & outside temperature and direction",
    "only inside temperature",
}
SUN_TYPES_OUTSIDE = {
    "in- & outside temperature",
    "in- & outside temperature and direction",
    "outside temperature and direction",
    "only outside temperature",
}
SUN_TYPES_DIRECTION = {
    "in- & outside temperature and direction",
    "outside temperature and direction",
    "only direction",
}

NIGHT_ACTIONS = {"down", "middle", "Xmas", "frost", "OpenInSunProtect"}
NIGHT_AUTO_ACTIONS = {
    "Down_Brightness",
    "Down_LivingTime",
    "Down_SleepTime",
    "Down_ChildrenTime",
    "Down_Complete",
    "Down_Late",
    "Sunset_down",
    "GoldenHour_down",
    "Elevation_down",
}
NO_ACTIONS = {"none", "", "undefined", "null"}

BUTTONS = (
    "openAll",
    "closeAll",
    "openLiving",
    "closeLiving",
    "openSleep",
    "closeSleep",
    "openChildren",
    "closeChildren",
    "sunProtect",
    "sunProtectLiving",
    "sunProtectSleep",
    "sunProtectChildren",
    "autoAll",
)


def num(value: Any) -> float:
    """parseFloat(String(value)); NaN when it is not a number."""
    try:
        return float(str(value).strip().replace(",", "."))
    except (TypeError, ValueError):
        return math.nan


def same(a: Any, b: Any) -> bool:
    """JavaScript's loose == for the heights (strings and numbers)."""
    na, nb = num(a), num(b)
    if math.isnan(na) or math.isnan(nb):
        return str(a) == str(b)
    return na == nb


TOMORROW_PREFIX = "tomorrow:"
POSITION_WAIT = 300.0
POSITION_POLL = 5.0


def _match_contact_kind(value: str, must: str) -> str:
    """Translate between a contact (true/false) and a window handle (0/1/2).

    In ioBroker the configured closed state fits the device. After the move to Home Assistant
    a contact may have been replaced by a handle or the other way round; the closed state of
    the configuration then still has to match "closed".
    """
    if must in ("true", "false") and value in ("0", "1", "2"):
        return "false" if value == "0" else "true"
    if must in ("0", "1", "2") and value in ("true", "false"):
        return "0" if value == "false" else "2"
    return value


def js_round(value: float) -> float:
    return math.floor(value + 0.5)


def truthy(value: Any) -> bool:
    return value is True or value in ("true", "on", "1", 1)


@dataclass
class Shutter:
    """One shutter row of the configuration with its runtime values."""

    cfg: dict[str, Any]
    currentAction: str = "none"
    currentHeight: Any = None
    triggerAction: str | None = None
    triggerHeight: Any = None
    oldHeight: Any = None
    firstCompleteUp: bool = False
    alarmTriggerAction: str | None = None
    alarmTriggerLevel: Any = None
    lastAutoAction: str | None = None
    # switches shutters.autoUp/autoDown/autoSun
    auto_up: bool = True
    auto_down: bool = True
    auto_sun: bool = True
    # end of sun protection after the brightness delay: "" (no timer), "running", "0" (expired)
    sunProtectEndtimerid: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def name(self) -> str:
        return str(self.cfg.get("shutterName") or self.cfg.get("name"))

    @property
    def key(self) -> str:
        """The adapter's nameDevice."""
        return "".join("_" if c in ".;, " else c for c in self.name)

    @property
    def entity(self) -> str:
        return str(self.cfg.get("name") or "")

    @property
    def enabled(self) -> bool:
        return truthy(self.cfg.get("enabled"))

    def c(self, key: str) -> Any:
        return self.cfg.get(key)

    def runtime(self) -> dict[str, Any]:
        data = {k: getattr(self, k) for k in RUNTIME_KEYS}
        data.update(
            shutterName=self.name,
            autoUp=self.auto_up,
            autoDown=self.auto_down,
            autoSun=self.auto_sun,
        )
        return data

    def restore(self, data: dict[str, Any]) -> None:
        for key in RUNTIME_KEYS:
            if key in data:
                setattr(self, key, data[key])
        self.auto_up = data.get("autoUp", True) is not False
        self.auto_down = data.get("autoDown", True) is not False
        self.auto_sun = data.get("autoSun", True) is not False


class Engine:
    """Port of the adapter's main.js and lib/*.js."""

    def __init__(self, platform: Platform, config: dict[str, Any]) -> None:
        self.p = platform
        self.config = apply_global_defaults(config)
        self.shutters = [Shutter(apply_shutter_defaults(row)) for row in config.get("events", [])]
        # control.* states
        self.control: dict[str, bool] = {
            "Holiday": False,
            "schoolfree": False,
            "Xmas": False,
            "autoLiving": False,
            "autoSleep": False,
            "autoChildren": False,
        }
        self.info: dict[str, Any] = {"Xmas": None}
        # holiday / schoolfree adapters
        self.public_holiday = False
        self.public_holiday_tomorrow = False
        self.schoolfree_today = False
        self.schoolfree_tomorrow = False
        self.brightness_down = False
        self.azimuth: float | None = None
        self.elevation: float | None = None
        self.times: DriveTimes | None = None
        self.drive_count = 0
        self.last_light_change: dict[str, Any] = {}
        self.last_drives: list[dict[str, Any]] = []
        self.dry_run = bool(self.config.get("dryRun"))

    # ------------------------------------------------------------------ helpers
    @property
    def round_step(self) -> float:
        step = num(self.config.get("shutterStateRound"))
        return step if step and not math.isnan(step) else 1

    def pos(self, sh: Shutter) -> float | None:
        """Rounded position (Math.round(val / shutterStateRound) * shutterStateRound)."""
        value = self.p.position(sh.entity)
        if value is None:
            return None
        return js_round(value / self.round_step) * self.round_step

    async def wait_position(self, sh: Shutter, timeout: float = POSITION_WAIT) -> float | None:
        """Position of the shutter; waits while the actor is unavailable.

        Homematic actors are sometimes unavailable in Home Assistant for a moment after a drive.
        A window opened in that moment must still lift the shutter (lockout protection).
        """
        waited = 0.0
        pos = self.pos(sh)
        while pos is None and waited < timeout:
            await self.p.sleep(POSITION_POLL)
            waited += POSITION_POLL
            pos = self.pos(sh)
        return pos

    def window(self, sh: Shutter) -> tuple[str, str, str]:
        """currentValue, mustValue, mustValueTilted of the window contact."""
        must = f"{_js_str(sh.c('triggerState'))}"
        tilted_cfg = sh.c("triggerStateTilted")
        must_tilted = must if tilted_cfg == "none" else _js_str(tilted_cfg)
        current = ""
        if sh.c("triggerID"):
            value = self.p.value(sh.c("triggerID"))
            current = _match_contact_kind(value, must) if value is not None else ""
        return current, must, must_tilted

    def alarm_active(self, alarm: str) -> bool:
        entity = self.config.get(alarm)
        if not entity:
            return False
        return truthy(self.p.value(entity))

    def pending_alarm(self, sh: Shutter) -> bool:
        """checkPendingAlarm: an alarm other than frost is active for the shutter."""
        return (
            (self.alarm_active("alarmWind1") and sh.c("enableAlarmWind1") is True)
            or (self.alarm_active("alarmWind2") and sh.c("enableAlarmWind2") is True)
            or (self.alarm_active("alarmRain") and sh.c("enableAlarmRain") is True)
            or (self.alarm_active("alarmFire") and sh.c("enableAlarmFire") is True)
            or sh.currentAction == "fire"
        )

    def frost_alarm(self) -> bool:
        return self.alarm_active("alarmFrost")

    def in_summer_not_down(self, sh: Shutter) -> bool:
        if in_period(self.p.now().date(), self.config.get("SummerStart"), self.config.get("SummerEnd")):
            return sh.c("inSummerNotDown") is True
        return False

    def xmas_level(self, sh: Shutter) -> float:
        if truthy(sh.c("useXmasLevel")) and self.control["Xmas"]:
            return num(sh.c("XmasLevel"))
        return -1

    def now_hhmm(self) -> str:
        return hhmm(self.p.now())

    async def delay(self, seconds_cfg: Any) -> None:
        """The adapter waits value*1000 ms, or 20 ms when the value is 0."""
        value = num(seconds_cfg)
        await self.p.sleep(value if value and not math.isnan(value) else 0.02)

    async def set_shutter(self, sh: Shutter, height: Any, reason: str) -> None:
        """setShutterState."""
        target = num(height)
        if math.isnan(target):
            return
        self.drive_count += 1
        self.last_drives.insert(
            0,
            {"time": self.p.now().isoformat(timespec="seconds"), "shutter": sh.name,
             "position": target, "reason": reason, "dry_run": self.dry_run},
        )
        del self.last_drives[50:]
        _LOGGER.info("%s%s -> %s%% (%s)", "[Probelauf] " if self.dry_run else "", sh.name, target, reason)
        if not self.dry_run:
            try:
                await self.p.set_position(sh.entity, target, reason)
            except Exception:  # noqa: BLE001 - like the adapter: log and go on
                _LOGGER.exception("Could not drive %s", sh.name)
        self.p.notify()

    def set_info(self, sh: Shutter) -> None:
        """setShutterInfo."""
        self.p.notify()

    def enabled(self, filt) -> list[Shutter]:
        return [s for s in self.shutters if s.enabled and filt(s)]

    # ------------------------------------------------------------------ start
    async def start(self, restored: dict[str, Any] | None = None) -> None:
        restored = restored or {}
        for sh in self.shutters:
            data = restored.get("shutters", {}).get(sh.key)
            if data:
                sh.restore(data)
        for key, value in restored.get("control", {}).items():
            if key in self.control:
                self.control[key] = bool(value)
        self.info["Xmas"] = restored.get("infoXmas")
        if "dryRun" in restored:
            self.dry_run = bool(restored["dryRun"])
        self.read_external_states()
        self.adopt_positions()
        self.sync_xmas()
        self.p.schedule_daily("calcTimer", "02:30", self.calc_timer)
        self.p.schedule_daily("xmasTimer", "00:00", self._xmas_job)
        self.calc_sun_pos()
        self.shutter_drive_calc()
        self.p.notify()

    def adopt_positions(self) -> None:
        """Take over the reported position of every shutter that has none yet (adapter start)."""
        for sh in self.shutters:
            if sh.currentHeight is not None:
                continue
            pos = self.pos(sh)
            if pos is None:
                continue
            sh.currentHeight = pos
            sh.oldHeight = pos
            if sh.triggerHeight is None:
                sh.triggerHeight = pos

    def read_external_states(self) -> None:
        """checkActualStates for the entities of the holiday, schoolfree and auto triggers."""
        cfg = self.config
        if cfg.get("HolidayDP"):
            value = self.p.value(cfg["HolidayDP"])
            if value is not None:
                self.control["Holiday"] = truthy(value)
        if cfg.get("schoolfreeDP"):
            value = self.p.value(cfg["schoolfreeDP"])
            if value is not None:
                self.control["schoolfree"] = truthy(value)
        for area in AREAS:
            entity = cfg.get(f"triggerAuto{area}")
            if entity:
                value = self.p.value(entity)
                if value is not None:
                    self.control[f"auto{area}"] = truthy(value)
        if cfg.get("publicHolidays") is True:
            self.public_holiday = self._flag("publicHolidayTodayEntity", "publicHolidayInverted")
            self.public_holiday_tomorrow = self._flag_tomorrow("publicHoliday")
        if cfg.get("schoolfree") is True:
            self.schoolfree_today = self._flag("schoolfreeTodayEntity", "schoolfreeInverted")
            self.schoolfree_tomorrow = self._flag_tomorrow("schoolfree")

    def _entity_flag(self, entity: Any, inverted: bool) -> bool:
        """State of a holiday entity; an unknown state never counts as a holiday."""
        if not entity:
            return False
        value = self.p.value(entity)
        if value is None:
            return False
        return truthy(value) != inverted

    def _flag(self, key: str, inverted_key: str) -> bool:
        return self._entity_flag(self.config.get(key), self.config.get(inverted_key) is True)

    def _flag_tomorrow(self, prefix: str) -> bool:
        """Tomorrow's flag: its own entity, else what the host derives from today's entity.

        The host answers "tomorrow:<entity>" for calendars and workday sensors.
        """
        inverted = self.config.get(f"{prefix}Inverted") is True
        entity = self.config.get(f"{prefix}TomorrowEntity")
        if entity:
            return self._entity_flag(entity, inverted)
        today = self.config.get(f"{prefix}TodayEntity")
        return self._entity_flag(f"{TOMORROW_PREFIX}{today}", inverted) if today else False

    def holiday_entities(self) -> dict[str, str]:
        """Today's holiday entities whose state for tomorrow the host has to derive."""
        result = {}
        for prefix in ("publicHoliday", "schoolfree"):
            today = self.config.get(f"{prefix}TodayEntity")
            if today and not self.config.get(f"{prefix}TomorrowEntity"):
                result[prefix] = today
        return result

    async def holidays_changed(self) -> None:
        """The host has new values for the holiday entities."""
        self.read_external_states()
        self.shutter_drive_calc()

    async def _xmas_job(self) -> None:
        self.sync_xmas()

    def sync_xmas(self) -> None:
        """syncXmasState: control.Xmas follows the period; a manual change is kept until it changes."""
        in_xmas = in_period(self.p.now().date(), self.config.get("XMasStart"), self.config.get("XMasEnd"))
        if self.info.get("Xmas") is None or bool(self.info["Xmas"]) != in_xmas:
            self.control["Xmas"] = in_xmas
            self.info["Xmas"] = in_xmas
            self.p.notify()

    async def calc_timer(self) -> None:
        """Nightly reset at 02:30 (calcTimer)."""
        self.read_external_states()
        self.shutter_drive_calc()
        for sh in self.shutters:
            value = self.p.position(sh.entity)
            if value is None:
                continue
            sh.currentAction = "none"
            sh.triggerAction = "none"
            sh.firstCompleteUp = True
            sh.lastAutoAction = "none"
            sh.alarmTriggerAction = "none"
            sh.currentHeight = self.pos(sh)
            sh.oldHeight = sh.currentHeight
        self.p.notify()

    # ------------------------------------------------------------------ sun
    def calc_sun_pos(self) -> None:
        azimuth, elevation = self.p.sun_position()
        self.azimuth = round(10 * azimuth) / 10
        self.elevation = round(10 * elevation) / 10

    async def sun_pos_tick(self) -> None:
        """Every 5 minutes: new sun position, then sun protection and elevation down."""
        old = (self.azimuth, self.elevation)
        self.calc_sun_pos()
        self.p.notify()
        if old[0] != self.azimuth:
            self.p.spawn(self.sun_protect())
        if old[1] != self.elevation:
            self.p.spawn(self.elevation_down())

    # ------------------------------------------------------------------ times
    def shutter_drive_calc(self) -> None:
        """shutterDriveCalc: compute the day's times and (re)schedule all drive jobs."""
        now = self.p.now()
        sun = self.p.sun_times(now.date())
        flags = DayFlags(
            day=js_day(now.date()),
            holiday=self.control["Holiday"],
            schoolfree_control=self.control["schoolfree"],
            public_holiday=self.public_holiday,
            public_holiday_tomorrow=self.public_holiday_tomorrow,
            schoolfree_today=self.schoolfree_today,
            schoolfree_tomorrow=self.schoolfree_tomorrow,
        )
        self.times = calc_drive_times(self.config, sun, flags)
        times = self.times
        self.p.schedule_daily("shutterUpGoldenHourEnd", times.golden_hour_end,
                              lambda: self.astro_up("goldenhour End", "GoldenHour_up"))
        self.p.schedule_daily("shutterDownGoldenHour", times.golden_hour,
                              lambda: self.astro_down("goldenhour", "GoldenHour_down"))
        self.p.schedule_daily("shutterUpSunrise", times.sunrise, lambda: self.astro_up("sunrise", "Sunrise_up"))
        self.p.schedule_daily("shutterDownSunset", times.sunset, lambda: self.astro_down("sunset", "Sunset_down"))

        counts: dict[str, int] = {}
        for sh in self.shutters:
            if sh.enabled:
                counts[f"up:{sh.c('typeUp')}"] = counts.get(f"up:{sh.c('typeUp')}", 0) + 1
                counts[f"down:{sh.c('typeDown')}"] = counts.get(f"down:{sh.c('typeDown')}", 0) + 1
        offsets = area_start_offsets(
            times, counts, {a: self.control[f"auto{a}"] for a in AREAS}
        )
        for area in AREAS:
            self.p.schedule_daily(
                f"shutterUp{area}", times.up[area],
                lambda a=area, o=offsets["up"][area]: self.area_up(a, o),
            )
            self.p.schedule_daily(
                f"shutterDown{area}", times.down[area],
                lambda a=area, o=offsets["down"][area]: self.area_down(a, o),
            )
        if self.config.get("LateAllDown"):
            self.p.schedule_daily("shutterDownLate", self.config["LateAllDownTime"], self.down_late)
        else:
            self.p.cancel("shutterDownLate")
        self.p.schedule_daily("shutterDownComplete", self.config["betweenPositionTime"],
                              lambda: self.down_complete(offsets["down"]["Living"]))
        self.p.notify()

    # ------------------------------------------------------------------ drive up
    async def _drive_up(self, sh: Shutter, last_auto: str, reason: str, nogo: float | None) -> bool:
        """Common part of shutterUp<Area>, shutterSunriseSunset and shutterGoldenHour (up).

        Returns True when the adapter would wait the drive delay afterwards.
        """
        if not sh.auto_up:
            return False
        pending = self.pending_alarm(sh)
        if sh.currentAction in ("sunProtect", "OpenInSunProtect"):
            height = num(sh.c("heightDownSun"))
            sh.currentAction = "sunProtect"
        else:
            height = num(sh.c("heightUp"))
            sh.currentAction = "up"
        sh.alarmTriggerLevel = height
        sh.alarmTriggerAction = sh.currentAction
        if not pending:
            current, must, must_tilted = self.window(sh)
            pos = self.pos(sh)
            nogo_ok = True
            if nogo:
                changed = self.p.last_changed(sh.entity)
                nogo_ok = changed is None or self.p.now() >= changed + timedelta(seconds=nogo)
            if current in (must, must_tilted) or sh.c("autoDrive") not in ("onlyDown", "off"):
                if pos is not None and nogo_ok:
                    sh.currentHeight = height
                    sh.triggerHeight = sh.currentHeight
                    sh.triggerAction = sh.currentAction
                    if pos != height:
                        sh.lastAutoAction = last_auto
                        await self.set_shutter(sh, height, reason)
                    else:
                        self.set_info(sh)
            elif not sh.c("triggerID"):
                if pos is not None and nogo_ok:
                    sh.currentHeight = height
                    if pos != height:
                        sh.lastAutoAction = last_auto
                        await self.set_shutter(sh, height, reason)
                    else:
                        self.set_info(sh)
            elif sh.c("driveAfterClose") is True:
                sh.triggerHeight = height
                sh.triggerAction = sh.currentAction
        return True

    async def area_up(self, area: str, offset: int = 0) -> None:
        """shutterUp<Area>: first the shutters of the area, then those of the area (Automatik)."""
        key = AREA_KEYS[area]
        delay_cfg = self.config.get(f"driveDelayUp{area}")
        if offset:
            await self.p.sleep(offset * _delay_seconds(self.config.get("driveDelayUpLiving")))
        nogo = num(self.config.get("noGoTime")) * 60 if num(self.config.get("noGoTime")) else None
        result = self.enabled(lambda s: s.c("typeUp") == key)
        for sh in result:
            if await self._drive_up(sh, f"up_{area}Time", f"{area} up", nogo):
                await self.delay(delay_cfg)
        if self.control[f"auto{area}"]:
            count = len(result)
            await self.p.sleep((count or 1) * _delay_seconds(delay_cfg))
            for sh in self.enabled(lambda s: s.c("typeUp") == f"{key}-auto"):
                if await self._drive_up(sh, f"up_{area}Time", f"{area} (Automatik) up", nogo):
                    await self.delay(delay_cfg)
        self.p.notify()

    async def astro_up(self, type_up: str, last_auto: str) -> None:
        """Up at sunrise or at the end of the golden hour."""
        for sh in self.enabled(lambda s: s.c("typeUp") == type_up):
            if await self._drive_up(sh, last_auto, last_auto, None):
                await self.delay(self.config.get("driveDelayUpAstro"))
        self.p.notify()

    # ------------------------------------------------------------------ drive down
    def down_target(self, sh: Shutter, between: bool = True) -> tuple[float, str, float, str]:
        """Target height and action for the evening, plus the values remembered for alarms."""
        if between and self.now_hhmm() < str(self.config.get("betweenPositionTime")):
            if sh.c("betweenPosition") is True:
                target, action = num(sh.c("betweenPositionLevel")), "middle"
            else:
                target, action = num(sh.c("heightDown")), "down"
        else:
            target, action = num(sh.c("heightDown")), "down"
        xmas = self.xmas_level(sh)
        if xmas > -1:
            target, action = xmas, "Xmas"
        alarm_level, alarm_action = target, action
        if self.frost_alarm() and sh.c("enableAlarmFrost") is True and action != "Xmas":
            target, action = num(self.config.get("alarmFrostLevel")), "frost"
        return target, action, alarm_level, alarm_action

    async def _drive_down(self, sh: Shutter, last_auto: str, reason: str,
                          target: float, action: str, final_action: str | None = None) -> None:
        """Common part of all evening drives after the checks of the caller.

        final_action replaces the action that is stored (shutterDownComplete stores "down").
        """
        stored_action = final_action or action
        current, must, must_tilted = self.window(sh)
        pos = self.pos(sh)
        if current in (must, must_tilted) or sh.c("autoDrive") not in ("onlyUp", "off"):
            if pos is not None:
                sh.currentHeight = target
                sh.currentAction = stored_action
                if pos != target:
                    sh.lastAutoAction = last_auto
                    sh.triggerHeight = target
                    sh.triggerAction = stored_action
                    await self.set_shutter(sh, target, reason)
                else:
                    self.set_info(sh)
            self.p.spawn(self.drive_window_level(sh, target, action))
        elif not sh.c("triggerID"):
            if pos is not None:
                sh.currentHeight = target
                sh.currentAction = stored_action
                if pos != target:
                    sh.lastAutoAction = last_auto
                    await self.set_shutter(sh, target, reason)
                else:
                    self.set_info(sh)
        elif sh.c("driveAfterClose") is True:
            if pos is not None and pos != target:
                sh.triggerHeight = target
                sh.triggerAction = stored_action

    async def _down_checked(self, sh: Shutter, last_auto: str, reason: str) -> bool:
        """Evening drive with the checks every down drive makes (summer, autoDown, alarms)."""
        target, action, alarm_level, alarm_action = self.down_target(sh)
        if self.in_summer_not_down(sh) or not sh.auto_down:
            return False
        sh.alarmTriggerLevel = alarm_level
        sh.alarmTriggerAction = alarm_action
        if self.pending_alarm(sh):
            return False
        await self._drive_down(sh, last_auto, reason, target, action)
        return True

    async def area_down(self, area: str, offset: int = 0) -> None:
        """shutterDown<Area>."""
        key = AREA_KEYS[area]
        delay_cfg = self.config.get(f"driveDelayUp{area}")
        if offset:
            await self.p.sleep(offset * _delay_seconds(self.config.get("driveDelayUpLiving")))
        result = self.enabled(lambda s: s.c("typeDown") == key)
        for sh in result:
            if await self._down_checked(sh, f"Down_{area}Time", f"{area} down"):
                await self.delay(delay_cfg)
        if self.control[f"auto{area}"]:
            await self.p.sleep(len(result) * _delay_seconds(delay_cfg))
            for sh in self.enabled(lambda s: s.c("typeDown") == f"{key}-auto"):
                if await self._down_checked(sh, f"Down_{area}Time", f"{area} (Automatik) down"):
                    await self.delay(delay_cfg)
        self.p.notify()

    async def astro_down(self, type_down: str, last_auto: str) -> None:
        """Down at sunset or at the beginning of the golden hour."""
        for sh in self.enabled(lambda s: s.c("typeDown") == type_down):
            if await self._down_checked(sh, last_auto, last_auto):
                await self.delay(self.config.get("driveDelayUpAstro"))
        self.p.notify()

    async def elevation_down(self) -> None:
        """elevationDown: close when the sun sinks below the shutter's elevation (evening only)."""
        elevation, azimuth = self.elevation, self.azimuth
        if elevation is None or azimuth is None:
            return
        for sh in self.enabled(lambda s: s.c("typeDown") == "elevation"):
            target, action, alarm_level, alarm_action = self.down_target(sh)
            if self.in_summer_not_down(sh) or not sh.auto_down:
                continue
            limit = num(sh.c("elevation"))
            if not (limit - 1 <= elevation <= limit and sh.currentAction != "down" and azimuth > 180):
                continue
            sh.alarmTriggerLevel = alarm_level
            sh.alarmTriggerAction = alarm_action
            if self.pending_alarm(sh):
                continue
            await self._drive_down(sh, "Elevation_down", "Elevation down", target, action)
            await self.delay(self.config.get("driveDelayUpAstro"))
        if elevation <= num(self.config.get("sunProtEndElevation")):
            self.p.call_later("elevationSunProtect", 120, lambda: self.sun_protect())
        self.p.notify()

    async def down_late(self) -> None:
        """shutterDownLate: close the shutters marked "spät schließen" once more."""
        for sh in self.enabled(lambda s: s.c("LateDown") is True):
            target, action = num(sh.c("heightDown")), "down"
            sh.alarmTriggerLevel = target
            sh.alarmTriggerAction = action
            if self.frost_alarm() and sh.c("enableAlarmFrost") is True:
                target, action = num(self.config.get("alarmFrostLevel")), "frost"
            if self.pending_alarm(sh):
                continue
            current, must, must_tilted = self.window(sh)
            window_open = bool(sh.c("triggerID")) and current not in (must, must_tilted)
            if window_open and sh.c("autoDrive") in ("onlyUp", "off"):
                if sh.c("driveAfterClose") is True:
                    sh.triggerHeight = target
                    sh.triggerAction = action
                continue
            sh.currentHeight = target
            sh.currentAction = action
            sh.lastAutoAction = "Down_Late"
            sh.triggerHeight = target
            sh.triggerAction = action
            await self.set_shutter(sh, target, "Down late")
            self.p.spawn(self.drive_window_level(sh, target, action))
            await self.delay(self.config.get("driveDelayUpLiving"))
        self.p.notify()

    async def down_complete(self, delay_down: int = 0) -> None:
        """shutterDownComplete: from the intermediate position fully down."""
        for sh in self.enabled(lambda s: s.c("betweenPosition") is True and s.currentAction == "middle"):
            xmas = self.xmas_level(sh)
            target = xmas if xmas > -1 else num(sh.c("heightDown"))
            action = "Xmas" if xmas > -1 else "down"
            alarm_level, alarm_action = target, action
            if self.frost_alarm() and sh.c("enableAlarmFrost") is True and action != "Xmas":
                target, action = num(self.config.get("alarmFrostLevel")), "frost"
            if self.in_summer_not_down(sh) or not sh.auto_down:
                continue
            sh.alarmTriggerLevel = alarm_level
            sh.alarmTriggerAction = alarm_action
            if self.pending_alarm(sh):
                continue
            await self._drive_down(sh, "Down_Complete", "Complete down", target, action, final_action="down")
            await self.p.sleep(delay_down * _delay_seconds(self.config.get("driveDelayUpLiving")))
        self.p.notify()

    # ------------------------------------------------------------------ window level
    def window_down_level(self, sh: Shutter, current: str, action: str) -> float | None:
        """getWindowDownLevel of windowLevel.js."""
        if sh.c("useOpenWindowLevel") is not True or action == "frost":
            return None
        if not sh.c("triggerID") or current == "":
            return None
        must = _js_str(sh.c("triggerState"))
        if must == "none" or current == must:
            return None
        tilted_state = _js_str(sh.c("triggerStateTilted"))
        tilted = tilted_state not in ("none", "undefined") and current == tilted_state
        level = num(sh.c("triggerDriveTildet") if tilted else sh.c("triggerDrive"))
        return None if math.isnan(level) else level

    async def drive_window_level(self, sh: Shutter, closed_level: float, action: str) -> None:
        """driveWindowLevel: after closing, drive to the ventilation height of an open window."""
        current, _, _ = self.window(sh)
        level = self.window_down_level(sh, current, action)
        if level is None or level == closed_level:
            return
        run_time = num(self.config.get("currentShutterStateTime")) or 60
        await self.p.sleep(run_time)
        current, _, _ = self.window(sh)
        if self.window_down_level(sh, current, action) is None:
            return
        if self.pos(sh) == level:
            return
        sh.oldHeight = closed_level
        sh.currentHeight = level
        sh.currentAction = "triggered"
        await self.set_shutter(sh, level, "Window open")

    # ------------------------------------------------------------------ brightness
    def brightness_state(self, value: float) -> bool:
        """brightnessState."""
        now = self.now_hhmm()
        if now > str(self.config.get("lightsensorDownTime")) and value <= num(self.config.get("lightsensorDown")):
            return True
        return False

    def _light_values(self, sh: Shutter) -> tuple[float, float]:
        down = num(sh.c("lightValueDown"))
        up = num(sh.c("lightValueUp"))
        if math.isnan(down):
            down = num(self.config.get("lightsensorDown"))
        if math.isnan(up):
            up = num(self.config.get("lightsensorUp"))
        return down, up

    async def brightness_changed(self, value: float) -> None:
        """The brightness sensor changed (onStateChange for lightsensorUpDown)."""
        await self.shutter_brightness(value)
        if value == 0 and not self.brightness_down:
            async def at_down_time() -> None:
                await self.shutter_brightness(value)
                await self.p.sleep(10)
                self.brightness_down = self.brightness_state(value)
            self.p.schedule_daily("shutterDownBrightness", str(self.config.get("lightsensorDownTime")), at_down_time)
        elif value > 0:
            self.p.cancel("shutterDownBrightness")
        await self.p.sleep(10)
        self.brightness_down = self.brightness_state(value)

    async def shutter_brightness(self, value: float) -> None:
        """shutterBrightnessSensor with the brightness values per shutter."""
        now = self.now_hhmm()
        down_time = str(self.config.get("lightsensorDownTime"))
        up_time = str(self.config.get("lightsensorUpTime"))
        if now >= down_time and not self.brightness_down:
            for sh in self.enabled(lambda s: s.c("typeDown") == "lightsensor"):
                if value > self._light_values(sh)[0]:
                    continue
                target, action, alarm_level, alarm_action = self.down_target(sh)
                if self.in_summer_not_down(sh) or not sh.auto_down:
                    continue
                sh.alarmTriggerLevel = alarm_level
                sh.alarmTriggerAction = alarm_action
                if self.pending_alarm(sh):
                    continue
                await self._brightness_down(sh, target, action)
                await self.delay(self.config.get("driveDelayUpAstro"))
        elif up_time < now < down_time:
            for sh in self.enabled(lambda s: s.c("typeUp") == "lightsensor"):
                if value <= self._light_values(sh)[1] or not self.is_in_night_position(sh):
                    continue
                if not sh.auto_up:
                    continue
                if self.pending_alarm(sh):
                    continue
                await self._brightness_up(sh)
                await self.delay(self.config.get("driveDelayUpAstro"))
        self.p.notify()

    def is_in_night_position(self, sh: Shutter) -> bool:
        action = str(sh.triggerAction if str(sh.currentAction).startswith("triggered") else sh.currentAction)
        if action in NIGHT_ACTIONS or str(sh.lastAutoAction) in NIGHT_AUTO_ACTIONS:
            return True
        if action in NO_ACTIONS and str(sh.lastAutoAction) in NO_ACTIONS:
            height = num(sh.currentHeight)
            return height != num(sh.c("heightUp")) and height != num(sh.c("heightDownSun"))
        return False

    async def _brightness_down(self, sh: Shutter, target: float, action: str) -> None:
        current, must, must_tilted = self.window(sh)
        pos = self.pos(sh)
        day_positions = (num(sh.c("heightDownSun")), num(sh.c("heightUp")), num(sh.c("triggerDrive")))
        if current in (must, must_tilted) or sh.c("autoDrive") not in ("onlyUp", "off"):
            if pos is not None and pos != target and sh.triggerAction != "down":
                sh.currentHeight = target
                sh.currentAction = action
                sh.lastAutoAction = "Down_Brightness"
                sh.triggerHeight = target
                sh.triggerAction = action
                await self.set_shutter(sh, target, "Lightsensor down")
            elif pos == target and (not same(sh.currentHeight, target) or sh.currentAction != action):
                sh.currentHeight = target
                sh.currentAction = action
                self.set_info(sh)
            self.p.spawn(self.drive_window_level(sh, target, action))
        elif not sh.c("triggerID"):
            if pos is not None and pos != target and pos in day_positions:
                sh.currentHeight = target
                sh.currentAction = action
                sh.lastAutoAction = "Down_Brightness"
                await self.set_shutter(sh, target, "Lightsensor down")
            elif pos == target and (not same(sh.currentHeight, target) or sh.currentAction != action):
                sh.currentHeight = target
                sh.currentAction = action
                self.set_info(sh)
        elif sh.c("driveAfterClose") is True:
            if pos is not None and pos != target and pos in day_positions:
                sh.triggerHeight = target
                sh.triggerAction = action

    async def _brightness_up(self, sh: Shutter) -> None:
        if sh.currentAction in ("sunProtect", "OpenInSunProtect"):
            height, action = num(sh.c("heightDownSun")), "sunProtect"
        else:
            height, action = num(sh.c("heightUp")), "up"
        sh.alarmTriggerLevel = height
        sh.alarmTriggerAction = action
        current, must, must_tilted = self.window(sh)
        pos = self.pos(sh)
        if current in (must, must_tilted) or sh.c("autoDrive") not in ("onlyDown", "off"):
            if pos is not None and pos != height and sh.lastAutoAction != "up_Brightness":
                sh.currentAction = action
                sh.currentHeight = height
                sh.lastAutoAction = "up_Brightness"
                sh.triggerHeight = height
                sh.triggerAction = action
                await self.set_shutter(sh, height, "Lightsensor up")
            elif pos == height:
                sh.currentAction = action
                sh.currentHeight = height
                sh.triggerHeight = height
                sh.triggerAction = action
                self.set_info(sh)
        elif not sh.c("triggerID"):
            if pos is not None and pos != height and sh.lastAutoAction != "up_Brightness":
                sh.currentAction = action
                sh.currentHeight = height
                sh.lastAutoAction = "up_Brightness"
                await self.set_shutter(sh, height, "Lightsensor up")
            elif pos == height:
                sh.currentAction = action
                sh.currentHeight = height
                self.set_info(sh)
        elif sh.c("driveAfterClose") is True:
            sh.triggerHeight = height
            sh.triggerAction = action

    # ------------------------------------------------------------------ window contact
    async def trigger_changed(self, trigger_id: str) -> None:
        """triggerChange: a window or door contact changed."""
        for sh in self.enabled(lambda s: s.c("triggerID") == trigger_id):
            change = sh.c("triggerChange")
            if change in ("onlyUp", "upDown") or (change == "off" and sh.c("driveAfterClose") is True):
                if sh.extra.get("ignoreTriggerAutoState") is True or sh.auto_up:
                    await self._trigger_open(sh)
            if change in ("onlyDown", "upDown"):
                if sh.extra.get("ignoreTriggerAutoState") is True or sh.auto_down:
                    await self._trigger_closed(sh)
            if change == "off" and sh.c("driveAfterClose") is True:
                if sh.extra.get("ignoreTriggerAutoState") is True or sh.auto_down:
                    await self._trigger_closed_after(sh)
            await self.p.sleep(1)
        self.p.notify()

    def _convert(self, sh: Shutter) -> bool:
        """True when 0 means open (heightDown > heightUp)."""
        return not (num(sh.c("heightDown")) < num(sh.c("heightUp")))

    async def _trigger_open(self, sh: Shutter) -> None:
        current, must, must_tilted = self.window(sh)
        if current == must:
            return
        set_height = num(sh.c("triggerDriveTildet")) if current == must_tilted else num(sh.c("triggerDrive"))
        pos = await self.wait_position(sh)
        if pos is None:
            return
        current, must, must_tilted = self.window(sh)
        if current == must:
            return
        convert = self._convert(sh)
        if (
            pos != set_height
            and sh.c("triggerChange") != "off"
            and (
                (num(sh.c("triggerDriveTildet")) == set_height and pos != set_height and sh.currentAction == "triggered")
                or (pos < set_height and not convert)
                or (pos > set_height and convert)
            )
        ):
            await self.p.sleep(num(sh.c("trigDelyUp")) or 0.01)
            if sh.currentAction != "triggered":
                sh.triggerHeight = pos
                sh.triggerAction = sh.currentAction
            current, must, _ = self.window(sh)
            if current != must:
                sh.currentHeight = set_height
                sh.currentAction = "triggered"
                await self.set_shutter(sh, set_height, "Window opened")
        else:
            if sh.currentAction != "triggered":
                sh.triggerHeight = pos
                sh.triggerAction = sh.currentAction
            await self.shutter_state(sh, check_delay=False)

    async def _trigger_closed(self, sh: Shutter) -> None:
        current, must, _ = self.window(sh)
        if current == "" or current != must:
            return
        pos = self.pos(sh)
        if pos is None or sh.triggerHeight is None:
            return
        if sh.triggerAction is not None and pos != num(sh.triggerHeight) and pos == num(sh.currentHeight):
            await self.p.sleep(num(sh.c("trigDelyDown")) or 0.01)
            current, must, _ = self.window(sh)
            if current == must:
                sh.currentHeight = sh.triggerHeight
                sh.currentAction = sh.triggerAction
                await self.set_shutter(sh, sh.triggerHeight, "Window closed, back to last height")
        elif pos == num(sh.triggerHeight):
            sh.currentHeight = sh.triggerHeight
            sh.currentAction = sh.triggerAction
            self.set_info(sh)

    async def _trigger_closed_after(self, sh: Shutter) -> None:
        current, must, must_tilted = self.window(sh)
        if current == "" or current not in (must, must_tilted):
            return
        pos = self.pos(sh)
        if pos is None or sh.triggerHeight is None:
            return
        if pos != num(sh.triggerHeight) and pos != num(sh.c("heightDown")):
            await self.p.sleep(num(sh.c("trigDelyDown")) or 0.01)
            current, must, _ = self.window(sh)
            if current == must:
                sh.currentHeight = sh.triggerHeight
                sh.currentAction = sh.triggerAction
                await self.set_shutter(sh, sh.triggerHeight, "Window closed, drive to last requested height")
        elif pos == num(sh.triggerHeight):
            sh.currentHeight = sh.triggerHeight
            sh.currentAction = sh.triggerAction
            self.set_info(sh)

    # ------------------------------------------------------------------ position changes
    async def shutter_state(self, sh: Shutter, check_delay: bool) -> None:
        """shutterState: take over the reported position."""
        wait = 1.0
        if self.config.get("currentShutterState") is True and check_delay:
            wait = num(self.config.get("currentShutterStateTime")) or 60
        await self.p.sleep(wait)
        pos = self.pos(sh)
        if pos is not None and not same(sh.currentHeight, pos):
            sh.currentHeight = pos
            if sh.triggerAction == "Manu_Mode":
                sh.triggerHeight = sh.currentHeight
                sh.alarmTriggerAction = "Manu_Mode"
                sh.alarmTriggerLevel = pos
        self.p.notify()

    async def position_changed(self, entity_id: str) -> None:
        """A cover reported a new position: detect manual drives (main.js onStateChange)."""
        wait = 0.01
        if self.config.get("currentShutterState") is True:
            wait = num(self.config.get("currentShutterStateTime")) or wait
        await self.p.sleep(wait)
        for sh in [s for s in self.shutters if s.entity == entity_id]:
            pos = self.pos(sh)
            if pos is None:
                continue
            if sh.currentHeight is None:
                # first report of an actor that was unavailable at start: not a manual drive
                sh.currentHeight = sh.oldHeight = pos
                if sh.triggerHeight is None:
                    sh.triggerHeight = pos
                continue
            if not same(pos, sh.currentHeight) and not same(pos, sh.oldHeight):
                if self.config.get("blockManuMode") is True:
                    if same(pos, sh.c("heightUp")):
                        sh.currentAction = sh.triggerAction = "up"
                        sh.currentHeight = sh.triggerHeight = pos
                    elif same(pos, sh.c("heightDown")):
                        sh.currentAction = sh.triggerAction = "down"
                        sh.currentHeight = sh.triggerHeight = pos
                    elif same(pos, sh.c("heightDownSun")):
                        sh.currentAction = sh.triggerAction = "sunProtect"
                        sh.currentHeight = sh.triggerHeight = pos
                    else:
                        sh.currentAction = sh.triggerAction = "Manu_Mode"
                elif sh.firstCompleteUp is not True and sh.currentAction not in ("none", "OpenInSunProtect"):
                    sh.currentAction = sh.triggerAction = "Manu_Mode"
                elif (
                    sh.firstCompleteUp is True
                    and same(pos, sh.c("heightUp"))
                    and sh.currentAction not in ("up", "triggered", "triggered_Tilted")
                ):
                    # opened by hand in the morning before the automation: sun protection stays possible
                    sh.currentHeight = sh.triggerHeight = pos
                    sh.currentAction = "none"
                    sh.triggerAction = "Manu_Mode"
                    sh.firstCompleteUp = False
                else:
                    sh.currentAction = sh.triggerAction = "Manu_Mode"
                self.p.notify()
                await self.p.sleep(2)
                await self.shutter_state(sh, check_delay=False)
            elif same(pos, sh.currentHeight):
                await self.p.sleep(2)
                await self.shutter_state(sh, check_delay=False)
            await self.p.sleep(2)
            await self.p.sleep(5 + wait)
            sh.oldHeight = sh.currentHeight
            if sh.firstCompleteUp is True:
                sh.firstCompleteUp = False
            self.p.notify()

    # ------------------------------------------------------------------ buttons
    async def button(self, button: str) -> None:
        """buttonAction."""
        filters = {
            "openLiving": lambda s: s.c("typeUp") in ("living", "living-auto"),
            "closeLiving": lambda s: s.c("typeDown") in ("living", "living-auto"),
            "openSleep": lambda s: s.c("typeUp") in ("sleep", "sleep-auto"),
            "closeSleep": lambda s: s.c("typeDown") in ("sleep", "sleep-auto"),
            "openChildren": lambda s: s.c("typeUp") in ("children", "children-auto"),
            "closeChildren": lambda s: s.c("typeDown") in ("children", "children-auto"),
            "openAll": lambda s: s.c("typeUp") != "manual-only",
            "closeAll": lambda s: s.c("typeDown") != "manual-only",
            "sunProtect": lambda s: s.c("typeDown") != "manual-only",
            "sunProtectSleep": lambda s: s.c("typeDown") in ("sleep", "sleep-auto"),
            "sunProtectChildren": lambda s: s.c("typeDown") in ("children", "children-auto"),
            "sunProtectLiving": lambda s: s.c("typeDown") in ("living", "living-auto"),
            "autoAll": lambda s: s.c("typeUp") != "manual-only",
        }
        for sh in self.enabled(filters[button]):
            pos = self.pos(sh)
            if button.startswith("close"):
                target, action = num(sh.c("heightDown")), "down"
                sh.alarmTriggerLevel = target
                sh.alarmTriggerAction = action
                if self.frost_alarm() and sh.c("enableAlarmFrost") is True:
                    target, action = num(self.config.get("alarmFrostLevel")), "frost"
                await self._button_drive(sh, pos, target, action, button, alarm=False)
            elif button.startswith("open"):
                await self._button_drive(sh, pos, num(sh.c("heightUp")), "up", button)
            elif button.startswith("sunProtect"):
                await self._button_drive(sh, pos, num(sh.c("heightDownSun")), "manu_sunProtect", button)
            elif button == "autoAll" and pos is not None:
                if pos == num(sh.c("heightDownSun")):
                    await self._button_drive(sh, pos, pos, "sunProtect", button)
                elif pos == num(sh.c("heightUp")):
                    await self._button_drive(sh, pos, pos, "up", button)
                elif pos == num(sh.c("heightDown")):
                    await self._button_drive(sh, pos, pos, "down", button)
                else:
                    await self._button_drive(sh, pos, num(sh.c("heightUp")), "up", button)
            await self.delay(self.config.get("driveDelayUpLiving"))
        self.p.notify()

    async def _button_drive(self, sh: Shutter, pos: float | None, target: float, action: str,
                            button: str, alarm: bool = True) -> None:
        sh.currentHeight = target
        sh.triggerHeight = target
        sh.currentAction = action
        sh.triggerAction = action
        if alarm:
            sh.alarmTriggerLevel = target
            sh.alarmTriggerAction = action
        if pos != target:
            await self.set_shutter(sh, target, f"Button {button}")
        else:
            self.set_info(sh)

    # ------------------------------------------------------------------ alarms
    async def alarm_changed(self, alarm: str) -> None:
        """shutterAlarm: an alarm entity changed its value."""
        enable_key = "enable" + alarm[0].upper() + alarm[1:]
        status = {a: self.alarm_active(a) for a in ALARMS}
        levels = {a: num(self.config.get(f"{a}Level")) for a in ALARMS}
        for sh in self.enabled(lambda s: s.c(enable_key) is True):
            current, must, must_tilted = self.window(sh)
            window_open_after = (
                current != "" and current not in (must, must_tilted) and sh.c("driveAfterClose") is True
            )
            pending = self.pending_alarm(sh)
            others_off = all(not status[a] for a in ALARMS if a != alarm)
            if alarm == "alarmFire":
                if status["alarmFire"]:
                    if all(not status[a] for a in ("alarmWind1", "alarmWind2", "alarmRain", "alarmFrost")):
                        sh.alarmTriggerLevel = sh.currentHeight
                        sh.alarmTriggerAction = sh.currentAction
                    await self._alarm_drive(sh, levels[alarm], "fire")
                # end of the fire alarm: shutters stay blocked until openAll/closeAll
            elif alarm == "alarmFrost":
                await self._frost(sh, status, levels, current, must, must_tilted, window_open_after, pending)
            elif status[alarm]:
                pos = self.pos(sh)
                if pos is not None and not status["alarmFire"]:
                    if others_off:
                        if window_open_after:
                            sh.alarmTriggerLevel = sh.triggerHeight
                            sh.alarmTriggerAction = sh.triggerAction
                        else:
                            sh.alarmTriggerLevel = sh.currentHeight
                            sh.alarmTriggerAction = sh.currentAction
                    await self._alarm_drive(sh, levels[alarm], ALARM_STATE[alarm])
            else:
                await self._alarm_end(sh, alarm, status, levels, current, must, must_tilted,
                                      window_open_after, pending)
            await self.delay(self.config.get("driveDelayUpAstro"))
        self.p.notify()

    async def _alarm_drive(self, sh: Shutter, level: float, state: str) -> None:
        pos = self.pos(sh)
        sh.currentHeight = level
        sh.triggerHeight = level
        sh.currentAction = state
        sh.triggerAction = state
        if pos != level:
            await self.set_shutter(sh, level, f"Alarm {state}")
        else:
            self.set_info(sh)

    async def _alarm_end(self, sh: Shutter, alarm: str, status: dict[str, bool], levels: dict[str, float],
                         current: str, must: str, must_tilted: str, window_open_after: bool,
                         pending: bool) -> None:
        if not pending and not status["alarmFrost"]:
            if not _has_level(sh.alarmTriggerLevel):
                return
            if current in (must, must_tilted) or not sh.c("triggerID"):
                pos = self.pos(sh)
                level = num(sh.alarmTriggerLevel)
                sh.currentHeight = level
                sh.triggerHeight = level
                sh.currentAction = sh.alarmTriggerAction
                sh.triggerAction = sh.currentAction
                if pos is not None and pos != level:
                    await self.set_shutter(sh, level, f"{alarm} ended")
                else:
                    self.set_info(sh)
            elif window_open_after:
                sh.triggerHeight = num(sh.alarmTriggerLevel)
                sh.triggerAction = sh.alarmTriggerAction
                sh.currentHeight = sh.c("triggerDrive")
                sh.currentAction = "triggered"
                await self.set_shutter(sh, sh.currentHeight, f"{alarm} ended, window open")
        elif not status["alarmFire"]:
            # another alarm is still active: drive to the one with the highest priority
            if status["alarmFrost"]:
                if sh.alarmTriggerAction == "down":
                    sh.currentAction, sh.currentHeight = "frost", levels["alarmFrost"]
                else:
                    sh.currentAction, sh.currentHeight = sh.alarmTriggerAction, sh.alarmTriggerLevel
            for other in ("alarmWind1", "alarmWind2", "alarmRain"):
                if other != alarm and status[other]:
                    sh.currentHeight, sh.currentAction = levels[other], ALARM_STATE[other]
            sh.triggerHeight = sh.currentHeight
            sh.triggerAction = sh.currentAction
            await self.set_shutter(sh, sh.currentHeight, f"{alarm} ended, other alarm active")

    async def _frost(self, sh: Shutter, status: dict[str, bool], levels: dict[str, float], current: str,
                     must: str, must_tilted: str, window_open_after: bool, pending: bool) -> None:
        frost_level = levels["alarmFrost"]
        convert = self._convert(sh)
        others_off = not (status["alarmWind1"] or status["alarmWind2"] or status["alarmRain"] or status["alarmFire"])
        if status["alarmFrost"]:
            pos = self.pos(sh)
            if pos is None or status["alarmFire"]:
                return
            if pos != frost_level:
                if window_open_after:
                    if others_off:
                        sh.alarmTriggerLevel = sh.triggerHeight
                        sh.alarmTriggerAction = sh.triggerAction
                    trig = num(sh.triggerHeight)
                    if (trig < frost_level and not convert) or (trig > frost_level and convert):
                        sh.triggerHeight = frost_level
                        sh.triggerAction = "frost"
                elif same(self.p.position(sh.entity), sh.c("heightDown")) and (
                    current in (must, must_tilted) or current == ""
                ):
                    # frost only acts on closed shutters (they could freeze)
                    if others_off:
                        sh.alarmTriggerLevel = sh.currentHeight
                        sh.alarmTriggerAction = sh.currentAction
                    if (pos < frost_level and not convert) or (pos > frost_level and convert):
                        await self._alarm_drive(sh, frost_level, "frost")
            else:
                if window_open_after:
                    if others_off:
                        sh.alarmTriggerLevel = sh.triggerHeight
                        sh.alarmTriggerAction = sh.triggerAction
                elif current in (must, must_tilted) or current == "":
                    if others_off:
                        sh.alarmTriggerLevel = sh.currentHeight
                        sh.alarmTriggerAction = sh.currentAction
                sh.currentHeight = sh.triggerHeight = frost_level
                sh.currentAction = sh.triggerAction = "frost"
                self.set_info(sh)
        elif not pending:
            if not _has_level(sh.alarmTriggerLevel):
                return
            if current in (must, must_tilted) or not sh.c("triggerID"):
                pos = self.pos(sh)
                level = num(sh.alarmTriggerLevel)
                sh.currentHeight = sh.triggerHeight = level
                sh.currentAction = sh.triggerAction = sh.alarmTriggerAction
                if pos is not None and pos != level:
                    await self.set_shutter(sh, level, "Frost alarm ended")
                else:
                    self.set_info(sh)
            elif window_open_after:
                sh.triggerHeight = num(sh.alarmTriggerLevel)
                sh.triggerAction = sh.alarmTriggerAction
                sh.currentHeight = sh.c("triggerDrive")
                sh.currentAction = "triggered"
                await self.set_shutter(sh, sh.currentHeight, "Frost alarm ended, window open")
        elif not status["alarmFire"]:
            for other in ("alarmWind1", "alarmWind2", "alarmRain"):
                if status[other]:
                    sh.currentHeight, sh.currentAction = levels[other], ALARM_STATE[other]
            sh.triggerHeight = sh.currentHeight
            sh.triggerAction = sh.currentAction
            await self.set_shutter(sh, sh.currentHeight, "Frost alarm ended, other alarm active")

    # ------------------------------------------------------------------ sun protection
    async def sun_protect(self, sensor_id: str | None = None) -> None:
        """sunProtect.js."""
        await self.p.sleep(2)
        elevation, azimuth = self.elevation, self.azimuth
        if elevation is None or azimuth is None:
            return

        def uses_sensor(s: Shutter) -> bool:
            return not sensor_id or sensor_id in (s.c("tempSensor"), s.c("outsideTempSensor"), s.c("lightSensor"))

        end_elevation = num(self.config.get("sunProtEndElevation"))
        if elevation > end_elevation:
            for sh in self.enabled(uses_sensor):
                drives_before = self.drive_count
                if sh.auto_sun:
                    await self._sun_protect_shutter(sh, elevation, azimuth)
                if self.drive_count != drives_before:
                    await self.delay(self.config.get("driveDelayUpAstro"))
            self.p.notify()
            return

        # end of the sun protection at the elevation limit
        for sh in self.enabled(uses_sensor):
            if not (end_elevation - 1 <= elevation <= int(end_elevation)):
                continue
            if sh.currentAction not in ("sunProtect", "manu_sunProtect") or not sh.auto_sun:
                continue
            drives_before = self.drive_count
            current, must, must_tilted = self.window(sh)
            pending = self.pending_alarm(sh)
            pos = self.pos(sh)
            hds = num(sh.c("heightDownSun"))
            if (current in (must, must_tilted) or sh.c("autoDrive") not in ("onlyDown", "off")
                    or not sh.c("triggerID")):
                sh.sunProtectEndtimerid = ""
                if not pending:
                    if (pos is not None and sh.c("KeepSunProtect") is False
                            and (pos == hds or pos == num(sh.currentHeight))):
                        sh.currentAction = "up"
                        sh.currentHeight = sh.c("heightUp")
                        sh.lastAutoAction = "up_Sunprotect_end"
                        await self.set_shutter(sh, sh.c("heightUp"), "Sun protection end (elevation)")
                elif sh.alarmTriggerAction == "sunProtect":
                    sh.alarmTriggerLevel = num(sh.c("heightUp"))
                    sh.alarmTriggerAction = "none"
            if current not in (must, must_tilted) and sh.c("driveAfterClose") is True:
                sh.sunProtectEndtimerid = ""
                if not pending:
                    if (pos is not None and sh.triggerAction in ("sunProtect", "manu_sunProtect")
                            and sh.c("KeepSunProtect") is False
                            and (num(sh.triggerHeight) == hds or pos == num(sh.currentHeight))):
                        sh.triggerHeight = num(sh.c("heightUp"))
                        sh.triggerAction = "up"
                elif sh.alarmTriggerAction == "sunProtect":
                    sh.alarmTriggerLevel = num(sh.c("heightUp"))
                    sh.alarmTriggerAction = "none"
            if self.drive_count != drives_before:
                await self.delay(self.config.get("driveDelayUpAstro"))
        self.p.notify()

    async def _sun_protect_shutter(self, sh: Shutter, elevation: float, azimuth: float) -> None:
        kind = sh.c("type")
        uses_inside = kind in SUN_TYPES_INSIDE
        uses_outside = kind in SUN_TYPES_OUTSIDE
        uses_direction = kind in SUN_TYPES_DIRECTION
        if not (uses_inside or uses_outside or uses_direction):
            return  # "off" or unknown
        current, must, must_tilted = self.window(sh)
        closed = current in (must, must_tilted)
        no_trigger = not sh.c("triggerID")
        temp_ok = not uses_inside or bool(sh.c("tempSensor"))
        if not ((closed or sh.c("autoDrive") != "off" or no_trigger) and temp_ok):
            return
        pending = self.pending_alarm(sh)
        convert = self._convert(sh)

        inside = self._sensor(sh.c("tempSensor")) if uses_inside else 0
        outside = self._sensor(sh.c("outsideTempSensor")) if uses_outside else 0
        light = self._sensor(sh.c("lightSensor")) if uses_outside else 0
        has_light = uses_outside and bool(sh.c("lightSensor"))

        heat_active = False
        height_down_sun: Any = sh.c("heightDownSun")
        heat = uses_outside and sh.c("heatProtection") is True
        if heat and num(sh.c("tempHeatProtection")) < outside and not same(sh.currentHeight, sh.c("heightDown")):
            heat_active = True
            height_down_sun = sh.c("heightDown")
        hds = num(height_down_sun)

        if has_light and sh.sunProtectEndtimerid != "" and num(sh.c("valueLight")) < light:
            # brighter again: cancel the delayed end
            self.p.cancel_call(f"sunProtectEnd:{sh.key}")
            sh.sunProtectEndtimerid = ""

        direction = num(sh.c("direction"))
        rng = num(sh.c("directionRange"))
        dir_min, dir_max = direction - rng, direction + rng
        in_direction = (not uses_direction) or (dir_min < azimuth < dir_max)

        def start_ok() -> bool:
            if not in_direction:
                return False
            if uses_inside and not inside > num(sh.c("tempInside")):
                return False
            if uses_outside:
                if not num(sh.c("tempOutside")) < outside:
                    return False
                if has_light and not num(sh.c("valueLight")) < light:
                    return False
            return True

        pos = self.pos(sh)
        # --- start, window closed or allowed to drive down
        if closed or sh.c("autoDrive") != "onlyUp" or no_trigger:
            if (start_ok() and (sh.currentAction != "sunProtect" or heat_active)
                    and sh.currentAction not in ("OpenInSunProtect", "Manu_Mode")):
                if not pending:
                    if pos is not None:
                        lower = (pos > hds and not convert) or (pos < hds and convert)
                        if (lower and pos == num(sh.currentHeight)
                                and (same(sh.currentHeight, sh.c("heightUp")) or heat_active
                                     or (heat and num(sh.c("tempHeatProtection")) < outside))):
                            sh.currentAction = "sunProtect"
                            sh.lastAutoAction = "down_Sunprotect"
                            sh.currentHeight = height_down_sun
                            await self.set_shutter(sh, hds, "Sun protection")
                        elif (pos == num(sh.c("heightDown")) and pos == num(sh.currentHeight)
                              and not same(sh.currentHeight, sh.c("heightUp"))
                              and sh.currentAction not in ("down", "middle", "Xmas")
                              and sh.firstCompleteUp is True):
                            sh.currentAction = "OpenInSunProtect"
                        elif (pos == hds and pos == num(sh.currentHeight)
                              and not same(sh.currentHeight, sh.c("heightUp"))
                              and not same(sh.currentHeight, sh.c("heightDown"))
                              and sh.currentAction == ""):
                            sh.currentAction = "sunProtect"
                else:
                    sh.alarmTriggerLevel = hds
                    sh.alarmTriggerAction = "sunProtect"
        # --- start while the window is open: remember for after closing
        if not closed and sh.c("driveAfterClose") is True:
            if start_ok() and sh.triggerAction not in ("sunProtect", "OpenInSunProtect", "Manu_Mode"):
                if not pending:
                    if pos is not None:
                        lower = (pos > hds and not convert) or (pos < hds and convert)
                        if (lower and pos == num(sh.currentHeight) and same(sh.currentHeight, sh.c("heightUp"))
                                and sh.triggerAction != "down" and sh.currentAction not in ("middle", "Xmas")):
                            sh.triggerHeight = hds
                            sh.triggerAction = "sunProtect"
                else:
                    sh.alarmTriggerLevel = hds
                    sh.alarmTriggerAction = "sunProtect"

        hyst_out = round((100 - num(sh.c("hysteresisOutside"))) / 100 * num(sh.c("tempOutside")), 2)
        hyst_in = round((100 - num(sh.c("hysteresisInside"))) / 100 * num(sh.c("tempInside")), 2)
        hyst_light = round((100 - num(sh.c("hysteresisLight"))) / 100 * num(sh.c("valueLight")), 2)

        def end_ok() -> bool:
            if uses_inside and inside < hyst_in:
                return True
            if uses_direction and dir_max < azimuth:
                return True
            if uses_outside:
                if hyst_out > outside:
                    return True
                if has_light and hyst_light > light and sh.sunProtectEndtimerid == "0":
                    return True
            return False

        def start_light_timer() -> None:
            if (has_light and sh.sunProtectEndtimerid == "" and hyst_light > light
                    and (sh.currentAction == "sunProtect"
                         or (sh.currentAction == "triggered" and sh.lastAutoAction == "down_Sunprotect"))
                    and sh.c("KeepSunProtect") is False):
                sh.sunProtectEndtimerid = "running"

                def expired() -> None:
                    sh.sunProtectEndtimerid = "0"

                self.p.call_later(f"sunProtectEnd:{sh.key}", num(sh.c("sunProtectEndDely")) * 60, expired)

        # --- end, window closed or allowed to drive up
        if closed or sh.c("autoDrive") != "onlyDown" or no_trigger:
            start_light_timer()
            if end_ok():
                if not pending:
                    if pos is not None:
                        if (sh.currentAction == "sunProtect" and sh.c("KeepSunProtect") is False
                                and (pos == hds or pos == num(sh.currentHeight))):
                            sh.sunProtectEndtimerid = ""
                            sh.currentAction = "up"
                            sh.currentHeight = sh.c("heightUp")
                            sh.lastAutoAction = "up_Sunprotect_end"
                            await self.set_shutter(sh, sh.c("heightUp"), "Sun protection end")
                        elif sh.currentAction == "OpenInSunProtect":
                            sh.sunProtectEndtimerid = ""
                            sh.currentAction = "none"
                elif sh.alarmTriggerAction == "sunProtect":
                    sh.sunProtectEndtimerid = ""
                    sh.alarmTriggerLevel = num(sh.c("heightUp"))
                    sh.alarmTriggerAction = "up"
        # --- end while the window is open
        if not closed and sh.c("driveAfterClose") is True:
            start_light_timer()
            if end_ok():
                if not pending:
                    if pos is not None:
                        if (sh.triggerAction == "sunProtect" and sh.c("KeepSunProtect") is False
                                and (num(sh.triggerHeight) == hds or pos == num(sh.currentHeight))):
                            sh.triggerHeight = num(sh.c("heightUp"))
                            sh.triggerAction = "up"
                        elif (sh.triggerAction == "sunProtect" and sh.c("KeepSunProtect") is False
                              and (num(sh.triggerHeight) == num(sh.c("heightUp")) or pos == num(sh.c("heightUp")))):
                            sh.triggerHeight = num(sh.c("heightUp"))
                            sh.triggerAction = "up"
                        elif sh.currentAction == "OpenInSunProtect":
                            sh.sunProtectEndtimerid = ""
                            sh.triggerAction = "none"
                elif sh.alarmTriggerAction == "sunProtect":
                    sh.sunProtectEndtimerid = ""
                    sh.alarmTriggerLevel = num(sh.c("heightUp"))
                    sh.alarmTriggerAction = "up"

    def _sensor(self, entity: Any) -> float:
        """Sensor value like `state?.val ? parseFloat(val) : 0`."""
        if not entity:
            return 0
        value = self.p.number(entity)
        return value if value is not None and not math.isnan(value) else 0

    async def sensor_changed(self, entity_id: str) -> None:
        """A temperature or light sensor of the sun protection changed."""
        light_entities = {s.c("lightSensor") for s in self.shutters if s.c("lightSensor")}
        if entity_id in light_entities:
            now = self.p.now()
            last = self.last_light_change.get(entity_id)
            # light sensors: at most every 2 minutes
            if last is not None and (now - last).total_seconds() / 60 <= 2:
                return
            self.last_light_change[entity_id] = now
        await self.sun_protect(entity_id)

    # ------------------------------------------------------------------ control
    async def set_control(self, key: str, value: bool) -> None:
        """A control.* switch changed."""
        self.control[key] = value
        if key in ("Holiday", "schoolfree", "autoLiving", "autoSleep", "autoChildren"):
            self.shutter_drive_calc()
        self.p.notify()

    async def external_changed(self, entity_id: str) -> None:
        """One of the global entities changed (holiday, schoolfree, auto triggers, alarms, light)."""
        cfg = self.config
        value = self.p.value(entity_id)
        if entity_id == cfg.get("HolidayDP") and value is not None:
            await self.set_control("Holiday", truthy(value))
        if entity_id == cfg.get("schoolfreeDP") and value is not None:
            await self.set_control("schoolfree", truthy(value))
        for area in AREAS:
            if entity_id == cfg.get(f"triggerAuto{area}") and value is not None:
                await self.set_control(f"auto{area}", truthy(value))
        if entity_id in (cfg.get("publicHolidayTodayEntity"), cfg.get("publicHolidayTomorrowEntity"),
                         cfg.get("schoolfreeTodayEntity"), cfg.get("schoolfreeTomorrowEntity")):
            self.read_external_states()
            self.shutter_drive_calc()
        if entity_id == cfg.get("lightsensorUpDown"):
            light = self.p.number(entity_id)
            if light is not None:
                await self.brightness_changed(light)
        for alarm in ALARMS:
            if entity_id == cfg.get(alarm):
                await self.alarm_changed(alarm)

    def state_dump(self) -> dict[str, Any]:
        """What the host stores to survive a restart (shutters.currentStates)."""
        return {
            "shutters": {sh.key: sh.runtime() for sh in self.shutters},
            "control": dict(self.control),
            "infoXmas": self.info.get("Xmas"),
            "dryRun": self.dry_run,
        }

    def entities_to_watch(self) -> dict[str, set[str]]:
        """Entities the host has to watch, by kind."""
        cfg = self.config
        global_entities = {
            cfg.get(k)
            for k in (
                "HolidayDP", "schoolfreeDP", "triggerAutoLiving", "triggerAutoSleep",
                "triggerAutoChildren", "lightsensorUpDown", *ALARMS,
                "publicHolidayTodayEntity", "publicHolidayTomorrowEntity",
                "schoolfreeTodayEntity", "schoolfreeTomorrowEntity",
            )
        }
        return {
            "global": {e for e in global_entities if e},
            "covers": {s.entity for s in self.shutters if s.entity},
            "triggers": {s.c("triggerID") for s in self.shutters if s.c("triggerID") and s.enabled},
            "sensors": {
                e
                for s in self.shutters if s.enabled
                for e in (s.c("tempSensor"), s.c("outsideTempSensor"), s.c("lightSensor"))
                if e
            },
        }


def _delay_seconds(value: Any) -> float:
    number = num(value)
    return number if number and not math.isnan(number) else 0.02


def _has_level(value: Any) -> bool:
    return not math.isnan(num(value))


def _js_str(value: Any) -> str:
    """String conversion like a JavaScript template string."""
    if value is True:
        return "true"
    if value is False:
        return "false"
    if value is None:
        return "undefined"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)
