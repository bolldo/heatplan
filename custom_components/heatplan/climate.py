"""Room thermostat entity (virtual) for Heatplan."""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    PRESET_AWAY,
    PRESET_BOOST,
    PRESET_COMFORT,
    PRESET_ECO,
    PRESET_NONE,
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import HeatplanConfigEntry
from .entity import HeatplanEntity
from .logic import (
    MODE_AWAY,
    MODE_BOOST,
    MODE_COMFORT,
    MODE_ECO,
    MODE_HOLIDAY,
    MODE_VACATION,
)

_PRESET_FOR_MODE = {
    MODE_COMFORT: PRESET_COMFORT,
    MODE_ECO: PRESET_ECO,
    MODE_BOOST: PRESET_BOOST,
    MODE_HOLIDAY: PRESET_AWAY,
    MODE_VACATION: PRESET_AWAY,
    MODE_AWAY: PRESET_AWAY,
}


async def async_setup_entry(
    hass: HomeAssistant, entry: HeatplanConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([HeatplanClimate(entry.runtime_data)])


class HeatplanClimate(HeatplanEntity, ClimateEntity):
    """Virtual room thermostat controlling all configured thermostats."""

    _attr_name = None
    _attr_translation_key = "room"
    _attr_hvac_modes = [HVACMode.AUTO, HVACMode.HEAT, HVACMode.OFF]
    _attr_preset_modes = [PRESET_NONE, PRESET_COMFORT, PRESET_ECO, PRESET_BOOST, PRESET_AWAY]
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.PRESET_MODE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_target_temperature_step = 0.5
    _attr_min_temp = 5.0
    _attr_max_temp = 30.0

    def __init__(self, controller) -> None:
        super().__init__(controller, "climate")

    @property
    def hvac_mode(self) -> HVACMode:
        return HVACMode(self.controller.hvac_mode)

    @property
    def hvac_action(self) -> HVACAction:
        return self.controller.hvac_action

    @property
    def current_temperature(self) -> float | None:
        return self.controller.current_temperature

    @property
    def target_temperature(self) -> float | None:
        decision = self.controller.decision
        return decision.temperature if decision else None

    @property
    def preset_mode(self) -> str:
        decision = self.controller.decision
        return _PRESET_FOR_MODE.get(decision.mode, PRESET_NONE) if decision else PRESET_NONE

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        ctrl = self.controller
        decision = ctrl.decision
        return {
            "heatplan_mode": decision.mode if decision else None,
            "mode_until": decision.until.isoformat() if decision and decision.until else None,
            "next_switch": ctrl.next_switch.isoformat() if ctrl.next_switch else None,
            "comfort_temperature": ctrl.comfort,
            "eco_temperature": ctrl.eco,
            "controlled_entities": ctrl.climates,
        }

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        await self.controller.async_set_hvac_mode(str(hvac_mode))

    async def async_set_temperature(self, **kwargs: Any) -> None:
        if (hvac_mode := kwargs.get("hvac_mode")) is not None:
            await self.controller.async_set_hvac_mode(str(hvac_mode))
        if (temperature := kwargs.get(ATTR_TEMPERATURE)) is not None:
            await self.controller.async_set_temperature(float(temperature))

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        await self.controller.async_set_preset(preset_mode)

    async def async_turn_on(self) -> None:
        await self.controller.async_set_hvac_mode(HVACMode.AUTO)

    async def async_turn_off(self) -> None:
        await self.controller.async_set_hvac_mode(HVACMode.OFF)
