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
from .engine.iobroker_import import (
    ImportError_, apply_mapping, foreign_ids, parse_export, suggest, suggest_homematic,
    suggest_replacement_contact,
)

DOMAINS_BY_KIND = {
    "cover": ["cover"],
    "window": ["binary_sensor", "sensor", "input_boolean", "input_select"],
    "sensor": ["sensor", "input_number"],
    "global": ["binary_sensor", "input_boolean", "switch", "sensor", "calendar", "input_number"],
}
FLAG_DOMAINS = ["binary_sensor", "input_boolean", "switch", "calendar", "sensor"]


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

    @staticmethod
    def _extras_schema(defaults: dict[str, Any]) -> vol.Schema:
        def entity(key: str) -> Any:
            value = defaults.get(key) or None
            return vol.Optional(key, description={"suggested_value": value} if value else None)

        return vol.Schema(
            {
                entity("publicHolidayTodayEntity"): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain=FLAG_DOMAINS)
                ),
                entity("publicHolidayTomorrowEntity"): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain=FLAG_DOMAINS)
                ),
                entity("schoolfreeTodayEntity"): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain=FLAG_DOMAINS)
                ),
                entity("schoolfreeTomorrowEntity"): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain=FLAG_DOMAINS)
                ),
                vol.Optional("dryRun", default=bool(defaults.get("dryRun", True))): selector.BooleanSelector(),
            }
        )

    @staticmethod
    def _apply_extras(config: dict[str, Any], user_input: dict[str, Any]) -> dict[str, Any]:
        result = dict(config)
        for key in EXTRA_GLOBAL_DEFAULTS:
            if key == "dryRun":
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
        return self.async_show_form(step_id="extras", data_schema=self._extras_schema({"dryRun": True}))


class ShutterControlOptionsFlow(_MappingMixin, OptionsFlow):
    """Change the configuration after the setup."""

    def __init__(self) -> None:
        self._config = {}
        self._ids = []

    @property
    def _current(self) -> dict[str, Any]:
        return copy.deepcopy(self.config_entry.data.get(CONF_CONFIG, {}))

    def _save(self, config: dict[str, Any]) -> ConfigFlowResult:
        self.hass.config_entries.async_update_entry(self.config_entry, data={CONF_CONFIG: config})
        return self.async_create_entry(data={})

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id="init", menu_options=["global_settings", "shutters", "extras", "import_export"]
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

    async def async_step_shutters(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        current = self._current
        if user_input is not None:
            events = user_input.get("events") or []
            if not isinstance(events, list):
                return self.async_show_form(
                    step_id="shutters",
                    data_schema=vol.Schema({vol.Required("events", default=current.get("events", [])): selector.ObjectSelector()}),
                    errors={"events": "not_a_list"},
                )
            current["events"] = events
            return self._save(current)
        return self.async_show_form(
            step_id="shutters",
            data_schema=vol.Schema(
                {vol.Required("events", default=current.get("events", [])): selector.ObjectSelector()}
            ),
        )

    async def async_step_extras(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        current = self._current
        if user_input is not None:
            return self._save(self._apply_extras(current, user_input))
        return self.async_show_form(step_id="extras", data_schema=self._extras_schema(current))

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
