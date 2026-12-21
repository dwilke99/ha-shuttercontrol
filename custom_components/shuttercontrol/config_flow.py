"""Config flow of shuttercontrol: import of the ioBroker configuration and mapping of the ids."""
from __future__ import annotations

import copy
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr, entity_registry as er, selector

from .const import CONF_CONFIG, DOMAIN
from .engine.defaults import EXTRA_GLOBAL_DEFAULTS
from .engine.holidays import describe, holiday_candidates
from .engine.iobroker_import import (
    ImportError_, apply_mapping, foreign_ids, parse_export, suggest, suggest_homematic,
    suggest_replacement_contact,
)
from .settings import (
    ALARM_FIELDS, BRIGHTNESS_FIELDS, FLAG_DOMAINS, GENERAL_FIELDS, area_fields, global_schema, read_input,
    read_shutter, shutter_schema,
)

DOMAINS_BY_KIND = {
    "cover": ["cover"],
    "window": ["binary_sensor", "sensor", "input_boolean", "input_select"],
    "sensor": ["sensor", "input_number"],
    "global": ["binary_sensor", "input_boolean", "switch", "sensor", "calendar", "input_number"],
}
NEW_SHUTTER = "__new__"


def _import_schema() -> vol.Schema:
    return vol.Schema(
        {vol.Required("export"): selector.TextSelector(selector.TextSelectorConfig(multiline=True))}
    )


class _MappingMixin:
    """Shared steps for import, mapping and the extra settings."""

    _config: dict[str, Any]
    _ids: list[dict[str, str]]

    def _candidates(self, kind: str) -> dict[str, str]:
        domains = DOMAINS_BY_KIND[kind]
        return {
            state.entity_id: str(state.attributes.get("friendly_name") or state.entity_id)
            for state in self.hass.states.async_all(domains)  # type: ignore[attr-defined]
        }

    def _device_entities(self) -> list[dict[str, Any]]:
        """Entities with the identifiers of their device, for the Homematic suggestions."""
        hass = self.hass  # type: ignore[attr-defined]
        ent_reg = er.async_get(hass)
        dev_reg = dr.async_get(hass)
        result = []
        for state in hass.states.async_all(["cover", "binary_sensor", "sensor"]):
            entry = ent_reg.async_get(state.entity_id)
            device = dev_reg.async_get(entry.device_id) if entry and entry.device_id else None
            if device is None:
                continue
            result.append(
                {
                    "entity_id": state.entity_id,
                    "state": state.state,
                    "device_class": state.attributes.get("device_class"),
                    "identifiers": str(device.identifiers),
                }
            )
        return result

    def _mapping_schema(self) -> vol.Schema:
        fields: dict[Any, Any] = {}
        devices = self._device_entities()
        guesses: dict[str, str | None] = {}
        for item in self._ids:
            if item["id"].startswith("hm-rpc."):
                # same device only: a guess by name picks wrong sensors too easily
                guesses[item["id"]] = suggest_homematic(item["id"], devices)
            else:
                guesses[item["id"]] = suggest(item["label"], self._candidates(item["kind"]), item["id"])
        used = {g for g in guesses.values() if g}
        for item in self._ids:
            if item["kind"] == "window" and not guesses[item["id"]]:
                # the device was replaced: an unused Homematic contact of the same room
                guess = suggest_replacement_contact(item["label"], devices, used)
                if guess:
                    used.add(guess)
                    guesses[item["id"]] = guess
        for item in self._ids:
            guess = guesses[item["id"]]
            key = vol.Optional(item["id"], description={"suggested_value": guess} if guess else None)
            fields[key] = selector.EntitySelector(
                selector.EntitySelectorConfig(domain=DOMAINS_BY_KIND[item["kind"]])
            )
        return vol.Schema(fields)

    def _mapping_list(self) -> str:
        return "\n".join(f"- `{item['id']}`: {item['label']}" for item in self._ids) or "-"

    def _holiday_candidates(self) -> dict[str, list[dict[str, Any]]]:
        hass = self.hass  # type: ignore[attr-defined]
        ent_reg = er.async_get(hass)
        entities = []
        for state in hass.states.async_all(list(FLAG_DOMAINS)):
            entry = ent_reg.async_get(state.entity_id)
            entities.append(
                {
                    "entity_id": state.entity_id,
                    "name": str(state.attributes.get("friendly_name") or state.entity_id),
                    "platform": entry.platform if entry else None,
                }
            )
        return holiday_candidates(entities)

    def _extras_form(self, defaults: dict[str, Any]) -> tuple[vol.Schema, dict[str, str]]:
        """Form for holidays, school holidays and the dry run, with fitting entities suggested."""
        found = self._holiday_candidates()
        values = dict(defaults)
        # nothing chosen yet: suggest the best candidate
        for prefix, kind in (("publicHoliday", "public"), ("schoolfree", "school")):
            if not values.get(f"{prefix}TodayEntity") and found[kind]:
                values[f"{prefix}TodayEntity"] = found[kind][0]["entity_id"]
                values[f"{prefix}Inverted"] = found[kind][0]["inverted"]

        def entity(key: str) -> Any:
            value = values.get(key) or None
            return vol.Optional(key, description={"suggested_value": value} if value else None)

        picker = selector.EntitySelector(selector.EntitySelectorConfig(domain=list(FLAG_DOMAINS)))
        schema = vol.Schema(
            {
                entity("publicHolidayTodayEntity"): picker,
                entity("publicHolidayTomorrowEntity"): picker,
                vol.Optional("publicHolidayInverted", default=bool(values.get("publicHolidayInverted", False))):
                    selector.BooleanSelector(),
                entity("schoolfreeTodayEntity"): picker,
                entity("schoolfreeTomorrowEntity"): picker,
                vol.Optional("schoolfreeInverted", default=bool(values.get("schoolfreeInverted", False))):
                    selector.BooleanSelector(),
                vol.Optional("dryRun", default=bool(values.get("dryRun", True))): selector.BooleanSelector(),
            }
        )
        placeholders = {
            "feiertage": describe(found["public"], "- keine gefunden / none found"),
            "ferien": describe(found["school"], "- keine gefunden / none found"),
        }
        return schema, placeholders

    @staticmethod
    def _apply_extras(config: dict[str, Any], user_input: dict[str, Any]) -> dict[str, Any]:
        result = dict(config)
        for key, default in EXTRA_GLOBAL_DEFAULTS.items():
            if isinstance(default, bool):
                result[key] = bool(user_input.get(key, False))
            else:
                result[key] = user_input.get(key) or ""
        # without an entity the holiday / schoolfree flags cannot be read
        result["publicHolidays"] = bool(result.get("publicHolidayTodayEntity") or result.get("publicHolidayTomorrowEntity"))
        result["schoolfree"] = bool(result.get("schoolfreeTodayEntity") or result.get("schoolfreeTomorrowEntity"))
        return result


class ShutterControlConfigFlow(_MappingMixin, ConfigFlow, domain=DOMAIN):
    """Set up shuttercontrol."""

    VERSION = 1

    def __init__(self) -> None:
        self._config = {}
        self._ids = []
        self._shutter_index: int | None = None
        self._mapping: dict[str, str] = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return ShutterControlOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        return self.async_show_menu(step_id="user", menu_options=["import_export", "empty"])

    async def async_step_empty(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        self._config = {"events": [], "dryRun": True}
        return await self.async_step_extras()

    async def async_step_import_export(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        placeholders = {"error": ""}
        if user_input is not None:
            try:
                self._config = parse_export(user_input["export"])
            except ImportError_ as err:
                errors["export"] = "invalid_export"
                placeholders["error"] = str(err)
            else:
                self._ids = foreign_ids(self._config)
                return await self.async_step_mapping()
        return self.async_show_form(
            step_id="import_export", data_schema=_import_schema(), errors=errors,
            description_placeholders=placeholders,
        )

    async def async_step_mapping(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None or not self._ids:
            self._mapping = {k: v for k, v in (user_input or {}).items() if v}
            self._config = apply_mapping(self._config, self._mapping)
            return await self.async_step_extras()
        return self.async_show_form(
            step_id="mapping", data_schema=self._mapping_schema(),
            description_placeholders={"liste": self._mapping_list(), "anzahl": str(len(self._ids))},
        )

    async def async_step_extras(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            config = self._apply_extras(self._config, user_input)
            return self.async_create_entry(title="Shuttercontrol", data={CONF_CONFIG: config})
        schema, placeholders = self._extras_form({"dryRun": True})
        return self.async_show_form(step_id="extras", data_schema=schema, description_placeholders=placeholders)


class ShutterControlOptionsFlow(_MappingMixin, OptionsFlow):
    """Change the configuration after the setup."""

    def __init__(self) -> None:
        self._config = {}
        self._ids = []
        self._shutter_index: int | None = None

    @property
    def _current(self) -> dict[str, Any]:
        return copy.deepcopy(self.config_entry.data.get(CONF_CONFIG, {}))

    def _save(self, config: dict[str, Any]) -> ConfigFlowResult:
        self.hass.config_entries.async_update_entry(self.config_entry, data={CONF_CONFIG: config})
        return self.async_create_entry(data={})

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id="init",
            menu_options=[
                "shutters", "area_living", "area_sleep", "area_children", "general", "brightness", "alarms",
                "extras", "expert",
            ],
        )

    async def async_step_expert(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id="expert", menu_options=["global_settings", "shutters_json", "import_export"]
        )

    async def _global_form(self, step_id: str, fields: list[Any], user_input: dict[str, Any] | None) -> ConfigFlowResult:
        """One page of the global settings."""
        current = self._current
        if user_input is not None:
            current.update(read_input(fields, user_input))
            return self._save(current)
        return self.async_show_form(step_id=step_id, data_schema=global_schema(fields, current))

    async def async_step_area_living(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._global_form("area_living", area_fields("living"), user_input)

    async def async_step_area_sleep(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._global_form("area_sleep", area_fields("sleep"), user_input)

    async def async_step_area_children(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._global_form("area_children", area_fields("children"), user_input)

    async def async_step_general(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._global_form("general", GENERAL_FIELDS, user_input)

    async def async_step_brightness(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._global_form("brightness", BRIGHTNESS_FIELDS, user_input)

    async def async_step_alarms(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._global_form("alarms", ALARM_FIELDS, user_input)

    async def async_step_shutters(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choose the shutter to edit."""
        events = self._current.get("events", [])
        if user_input is not None:
            self._shutter_index = None if user_input["shutter"] == NEW_SHUTTER else int(user_input["shutter"])
            return await self.async_step_shutter()
        options = [
            selector.SelectOptionDict(
                value=str(index),
                label=str(row.get("shutterName") or row.get("name") or index)
                + ("" if row.get("enabled", True) else " (deaktiviert)"),
            )
            for index, row in enumerate(events)
        ]
        options.append(selector.SelectOptionDict(value=NEW_SHUTTER, label="+ Neuer Rollladen"))
        return self.async_show_form(
            step_id="shutters",
            data_schema=vol.Schema(
                {
                    vol.Required("shutter", default=options[0]["value"]): selector.SelectSelector(
                        selector.SelectSelectorConfig(options=options, mode=selector.SelectSelectorMode.LIST)
                    )
                }
            ),
        )

    def _sun_now(self) -> dict[str, str]:
        """Current sun azimuth and elevation, shown in the shutter form."""
        manager = getattr(self.config_entry, "runtime_data", None)
        engine = getattr(manager, "engine", None)
        def fmt(value: float | None) -> str:
            return "?" if value is None else f"{value:.0f}"
        return {
            "azimut": fmt(getattr(engine, "azimuth", None)),
            "hoehe": fmt(getattr(engine, "elevation", None)),
        }

    async def async_step_shutter(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Edit one shutter."""
        current = self._current
        events = current.setdefault("events", [])
        index = self._shutter_index
        row = events[index] if index is not None and index < len(events) else {}
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input.get("delete") and index is not None:
                del events[index]
                return self._save(current)
            if not user_input.get("name"):
                errors["name"] = "cover_required"
            else:
                new_row = read_shutter(user_input, row)
                if index is None:
                    events.append(new_row)
                else:
                    events[index] = new_row
                return self._save(current)
        return self.async_show_form(
            step_id="shutter",
            data_schema=shutter_schema(row, is_new=index is None),
            errors=errors,
            description_placeholders={
                "name": str(row.get("shutterName") or row.get("name") or "Neuer Rollladen"),
                **self._sun_now(),
            },
        )

    async def async_step_global_settings(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        current = self._current
        if user_input is not None:
            settings = dict(user_input.get("settings") or {})
            settings["events"] = current.get("events", [])
            return self._save(settings)
        settings = {k: v for k, v in current.items() if k != "events"}
        return self.async_show_form(
            step_id="global_settings",
            data_schema=vol.Schema(
                {vol.Required("settings", default=settings): selector.ObjectSelector()}
            ),
        )

    async def async_step_shutters_json(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        current = self._current
        schema = vol.Schema(
            {vol.Required("events", default=current.get("events", [])): selector.ObjectSelector()}
        )
        if user_input is not None:
            events = user_input.get("events") or []
            if not isinstance(events, list):
                return self.async_show_form(
                    step_id="shutters_json", data_schema=schema, errors={"events": "not_a_list"}
                )
            current["events"] = events
            return self._save(current)
        return self.async_show_form(step_id="shutters_json", data_schema=schema)

    async def async_step_extras(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        current = self._current
        if user_input is not None:
            return self._save(self._apply_extras(current, user_input))
        schema, placeholders = self._extras_form(current)
        return self.async_show_form(step_id="extras", data_schema=schema, description_placeholders=placeholders)

    async def async_step_import_export(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        placeholders = {"error": ""}
        if user_input is not None:
            try:
                self._config = parse_export(user_input["export"])
            except ImportError_ as err:
                errors["export"] = "invalid_export"
                placeholders["error"] = str(err)
            else:
                self._ids = foreign_ids(self._config)
                return await self.async_step_mapping()
        return self.async_show_form(
            step_id="import_export", data_schema=_import_schema(), errors=errors,
            description_placeholders=placeholders,
        )

    async def async_step_mapping(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None or not self._ids:
            mapping = {k: v for k, v in (user_input or {}).items() if v}
            config = apply_mapping(self._config, mapping)
            current = self._current
            for key in EXTRA_GLOBAL_DEFAULTS:
                config[key] = current.get(key, EXTRA_GLOBAL_DEFAULTS[key])
            config["publicHolidays"] = current.get("publicHolidays", False)
            config["schoolfree"] = current.get("schoolfree", False)
            return self._save(config)
        return self.async_show_form(
            step_id="mapping", data_schema=self._mapping_schema(),
            description_placeholders={"liste": self._mapping_list(), "anzahl": str(len(self._ids))},
        )
