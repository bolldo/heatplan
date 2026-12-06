"""Window-open binary sensor for Heatplan."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import HeatplanConfigEntry
from .entity import HeatplanEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: HeatplanConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([WindowOpenSensor(entry.runtime_data)])


class WindowOpenSensor(HeatplanEntity, BinarySensorEntity):
    _attr_translation_key = "window_open"
    _attr_device_class = BinarySensorDeviceClass.WINDOW

    def __init__(self, controller) -> None:
        super().__init__(controller, "window_open")

    @property
    def is_on(self) -> bool:
        return self.controller.window_open

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        ctrl = self.controller
        return {
            "by_sensor": ctrl.window_sensor_open,
            "by_temperature_drop": ctrl.window_drop_until is not None
            and not ctrl.window_sensor_open
            and ctrl.window_open,
        }
