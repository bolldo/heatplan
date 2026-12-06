"""Boost and vacation switches for Heatplan."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import HeatplanConfigEntry
from .entity import HeatplanEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: HeatplanConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    ctrl = entry.runtime_data
    async_add_entities([BoostSwitch(ctrl), VacationSwitch(ctrl)])


class BoostSwitch(HeatplanEntity, SwitchEntity):
    _attr_translation_key = "boost"
    _attr_icon = "mdi:fire"

    def __init__(self, controller) -> None:
        super().__init__(controller, "boost")

    @property
    def is_on(self) -> bool:
        return self.controller.boost_active

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        until = self.controller.boost_until
        return {"until": until.isoformat() if self.is_on and until else None}

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.controller.async_set_boost(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.controller.async_set_boost(False)


class VacationSwitch(HeatplanEntity, SwitchEntity):
    _attr_translation_key = "vacation"
    _attr_icon = "mdi:airplane"

    def __init__(self, controller) -> None:
        super().__init__(controller, "vacation")

    @property
    def is_on(self) -> bool:
        return self.controller.vacation

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.controller.async_set_vacation(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.controller.async_set_vacation(False)
