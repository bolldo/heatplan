"""Websocket API used by the Heizplan panel."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN
from .logic import serialize_schedule

if TYPE_CHECKING:
    from .controller import RoomController


@callback
def async_register_websocket_commands(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, ws_rooms)
    websocket_api.async_register_command(hass, ws_set_schedule)
    websocket_api.async_register_command(hass, ws_set_holidays)


def _controller(hass: HomeAssistant, entry_id: str) -> RoomController | None:
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
        return None
    return entry.runtime_data


@websocket_api.websocket_command({vol.Required("type"): "heatplan/rooms"})
@callback
def ws_rooms(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    registry = er.async_get(hass)
    rooms = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is not ConfigEntryState.LOADED:
            continue
        ctrl: RoomController = entry.runtime_data
        rooms.append(
            {
                "entry_id": entry.entry_id,
                "name": ctrl.name,
                "climate_entity_id": registry.async_get_entity_id(
                    "climate", DOMAIN, f"{entry.entry_id}_climate"
                ),
                "comfort": ctrl.comfort,
                "eco": ctrl.eco,
                "schedule": serialize_schedule(ctrl.schedule),
                "holidays": ctrl.raw_holidays,
            }
        )
    rooms.sort(key=lambda room: room["name"].lower())
    connection.send_result(msg["id"], {"rooms": rooms})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "heatplan/schedule/set",
        vol.Required("entry_id"): str,
        vol.Required("schedule"): dict,
    }
)
@websocket_api.async_response
async def ws_set_schedule(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    ctrl = _controller(hass, msg["entry_id"])
    if ctrl is None:
        connection.send_error(msg["id"], "not_found", "Raum nicht gefunden")
        return
    try:
        await ctrl.async_set_schedule(msg["schedule"])
    except (ValueError, KeyError) as err:
        connection.send_error(msg["id"], "invalid_format", str(err))
        return
    connection.send_result(msg["id"], {"schedule": serialize_schedule(ctrl.schedule)})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "heatplan/holidays/set",
        vol.Required("entry_id"): str,
        vol.Required("holidays"): list,
    }
)
@websocket_api.async_response
async def ws_set_holidays(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    ctrl = _controller(hass, msg["entry_id"])
    if ctrl is None:
        connection.send_error(msg["id"], "not_found", "Raum nicht gefunden")
        return
    try:
        await ctrl.async_set_holidays(msg["holidays"])
    except ValueError as err:
        connection.send_error(msg["id"], "invalid_format", str(err))
        return
    connection.send_result(msg["id"], {"holidays": ctrl.raw_holidays})
