"""Config and options flow for Heatplan."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import selector

from .const import (
    CONF_ADOPT_MANUAL,
    CONF_BOOST_DURATION,
    CONF_BOOST_TEMP,
    CONF_CLIMATES,
    CONF_COMFORT,
    CONF_DROP_DETECTION,
    CONF_DROP_DURATION,
    CONF_DROP_THRESHOLD,
    CONF_ECO,
    CONF_NAME,
    CONF_PRESENCE,
    CONF_SUMMER_ENABLED,
    CONF_SUMMER_END,
    CONF_SUMMER_START,
    CONF_TEMP_SENSOR,
    CONF_VACATION_TEMP,
    CONF_WINDOW_DELAY,
    CONF_WINDOW_SENSORS,
    CONF_WINDOW_TEMP,
    DEFAULTS,
    DOMAIN,
)
from .logic import parse_day_month


def _temp(minimum: float = 5, maximum: float = 30) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=minimum,
            max=maximum,
            step=0.5,
            unit_of_measurement="°C",
            mode=selector.NumberSelectorMode.BOX,
        )
    )


def _number(minimum: float, maximum: float, step: float, unit: str) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=minimum,
            max=maximum,
            step=step,
            unit_of_measurement=unit,
            mode=selector.NumberSelectorMode.BOX,
        )
    )


def _entities(**kwargs: Any) -> selector.EntitySelector:
    return selector.EntitySelector(selector.EntitySelectorConfig(**kwargs))


_CLIMATES = _entities(domain="climate", multiple=True)


class HeatplanConfigFlow(ConfigFlow, domain=DOMAIN):
    """Create a room."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            name = user_input[CONF_NAME].strip()
            self._async_abort_entries_match({CONF_NAME: name})
            if not user_input.get(CONF_CLIMATES):
                errors[CONF_CLIMATES] = "no_climates"
            elif user_input[CONF_ECO] > user_input[CONF_COMFORT]:
                errors["base"] = "eco_above_comfort"
            else:
                return self.async_create_entry(title=name, data={**user_input, CONF_NAME: name})

        schema = vol.Schema(
            {
                vol.Required(CONF_NAME): selector.TextSelector(),
                vol.Required(CONF_CLIMATES): _CLIMATES,
                vol.Required(CONF_COMFORT, default=DEFAULTS[CONF_COMFORT]): _temp(),
                vol.Required(CONF_ECO, default=DEFAULTS[CONF_ECO]): _temp(),
            }
        )
        if user_input:
            schema = self.add_suggested_values_to_schema(schema, user_input)
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return HeatplanOptionsFlow()


def _optional(key: str, value: Any) -> vol.Optional:
    """Optional field that can be cleared (suggested value instead of default)."""
    if value in (None, [], ""):
        return vol.Optional(key)
    return vol.Optional(key, description={"suggested_value": value})


class HeatplanOptionsFlow(OptionsFlow):
    """Edit room settings."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        current: dict[str, Any] = {
            **DEFAULTS,
            **self.config_entry.data,
            **self.config_entry.options,
        }
        errors: dict[str, str] = {}

        if user_input is not None:
            flat: dict[str, Any] = {}
            for key, value in user_input.items():
                if isinstance(value, dict):
                    flat.update(value)
                else:
                    flat[key] = value
            flat.setdefault(CONF_TEMP_SENSOR, None)
            flat.setdefault(CONF_WINDOW_SENSORS, [])
            flat.setdefault(CONF_PRESENCE, [])
            current.update(flat)
            try:
                parse_day_month(flat[CONF_SUMMER_START])
                parse_day_month(flat[CONF_SUMMER_END])
            except ValueError:
                errors["base"] = "invalid_date"
            if not flat.get(CONF_CLIMATES):
                errors[CONF_CLIMATES] = "no_climates"
            if flat[CONF_ECO] > flat[CONF_COMFORT]:
                errors["base"] = "eco_above_comfort"
            if not errors:
                flat.pop(CONF_NAME, None)
                return self.async_create_entry(data=flat)

        schema = vol.Schema(
            {
                vol.Required(CONF_CLIMATES, default=current[CONF_CLIMATES]): _CLIMATES,
                _optional(CONF_TEMP_SENSOR, current[CONF_TEMP_SENSOR]): _entities(
                    domain="sensor", device_class="temperature"
                ),
                vol.Required("temperatures"): section(
                    vol.Schema(
                        {
                            vol.Required(CONF_COMFORT, default=current[CONF_COMFORT]): _temp(),
                            vol.Required(CONF_ECO, default=current[CONF_ECO]): _temp(),
                            vol.Required(
                                CONF_BOOST_TEMP, default=current[CONF_BOOST_TEMP]
                            ): _temp(),
                            vol.Required(
                                CONF_BOOST_DURATION, default=current[CONF_BOOST_DURATION]
                            ): _number(5, 240, 5, "min"),
                            vol.Required(
                                CONF_VACATION_TEMP, default=current[CONF_VACATION_TEMP]
                            ): _temp(),
                        }
                    ),
                    {"collapsed": False},
                ),
                vol.Required("window"): section(
                    vol.Schema(
                        {
                            _optional(
                                CONF_WINDOW_SENSORS, current[CONF_WINDOW_SENSORS]
                            ): _entities(domain="binary_sensor", multiple=True),
                            vol.Required(
                                CONF_WINDOW_DELAY, default=current[CONF_WINDOW_DELAY]
                            ): _number(0, 600, 5, "s"),
                            vol.Required(
                                CONF_WINDOW_TEMP, default=current[CONF_WINDOW_TEMP]
                            ): _temp(0, 20),
                            vol.Required(
                                CONF_DROP_DETECTION, default=current[CONF_DROP_DETECTION]
                            ): selector.BooleanSelector(),
                            vol.Required(
                                CONF_DROP_THRESHOLD, default=current[CONF_DROP_THRESHOLD]
                            ): _number(0.3, 5, 0.1, "K"),
                            vol.Required(
                                CONF_DROP_DURATION, default=current[CONF_DROP_DURATION]
                            ): _number(5, 120, 5, "min"),
                        }
                    ),
                    {"collapsed": True},
                ),
                vol.Required("presence"): section(
                    vol.Schema(
                        {
                            _optional(CONF_PRESENCE, current[CONF_PRESENCE]): _entities(
                                domain=["person", "device_tracker", "binary_sensor", "input_boolean"],
                                multiple=True,
                            ),
                        }
                    ),
                    {"collapsed": True},
                ),
                vol.Required("summer"): section(
                    vol.Schema(
                        {
                            vol.Required(
                                CONF_SUMMER_ENABLED, default=current[CONF_SUMMER_ENABLED]
                            ): selector.BooleanSelector(),
                            vol.Required(
                                CONF_SUMMER_START, default=current[CONF_SUMMER_START]
                            ): selector.TextSelector(),
                            vol.Required(
                                CONF_SUMMER_END, default=current[CONF_SUMMER_END]
                            ): selector.TextSelector(),
                        }
                    ),
                    {"collapsed": True},
                ),
                vol.Required("behavior"): section(
                    vol.Schema(
                        {
                            vol.Required(
                                CONF_ADOPT_MANUAL, default=current[CONF_ADOPT_MANUAL]
                            ): selector.BooleanSelector(),
                        }
                    ),
                    {"collapsed": True},
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
