"""Status sensors for Heatplan."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import HeatplanConfigEntry
from .entity import HeatplanEntity
from .logic import ALL_MODES, is_comfort


async def async_setup_entry(
    hass: HomeAssistant, entry: HeatplanConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    ctrl = entry.runtime_data
    async_add_entities([ModeSensor(ctrl), NextSwitchSensor(ctrl)])


class ModeSensor(HeatplanEntity, SensorEntity):
    _attr_translation_key = "mode"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ALL_MODES

    def __init__(self, controller) -> None:
        super().__init__(controller, "mode")

    @property
    def native_value(self) -> str | None:
        decision = self.controller.decision
        return decision.mode if decision else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        decision = self.controller.decision
        return {
            "target_temperature": decision.temperature if decision else None,
            "until": decision.until.isoformat() if decision and decision.until else None,
        }


class NextSwitchSensor(HeatplanEntity, SensorEntity):
    _attr_translation_key = "next_switch"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, controller) -> None:
        super().__init__(controller, "next_switch")

    @property
    def native_value(self) -> datetime | None:
        return self.controller.next_switch

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        when = self.controller.next_switch
        if when is None:
            return {"next_period": None}
        comfort = is_comfort(self.controller.schedule, dt_util.as_local(when))
        return {"next_period": "comfort" if comfort else "eco"}
