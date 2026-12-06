"""Room controller: computes the target state and drives the thermostats."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.components.climate.const import (
    ATTR_HVAC_ACTION,
    ATTR_HVAC_MODES,
    ATTR_MAX_TEMP,
    ATTR_MIN_TEMP,
    ATTR_TARGET_TEMP_STEP,
    DOMAIN as CLIMATE_DOMAIN,
    HVACAction,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_ENTITY_ID,
    ATTR_TEMPERATURE,
    STATE_HOME,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import CALLBACK_TYPE, Context, Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import (
    EventStateChangedData,
    async_call_later,
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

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
    RESEND_AFTER_SECONDS,
    UPDATE_INTERVAL_SECONDS,
)
from .logic import (
    DEFAULT_SCHEDULE_RAW,
    Decision,
    Holiday,
    Inputs,
    Schedule,
    TemperatureDropDetector,
    decide,
    in_day_month_range,
    next_switch,
    parse_day_month,
    parse_holidays,
    parse_schedule,
    serialize_schedule,
)

_LOGGER = logging.getLogger(__name__)

HVAC_AUTO = "auto"
HVAC_HEAT = "heat"
HVAC_OFF = "off"

_BAD_STATES = (STATE_UNAVAILABLE, STATE_UNKNOWN)


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _parse_dt(value: Any) -> datetime | None:
    return dt_util.parse_datetime(value) if isinstance(value, str) else None


def _float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


class RoomController:
    """Controls all thermostats of one room."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, store: Store) -> None:
        self.hass = hass
        self.entry = entry
        self._store = store
        self.config: dict[str, Any] = {**DEFAULTS, **entry.data, **entry.options}

        self.schedule: Schedule = parse_schedule(DEFAULT_SCHEDULE_RAW)
        self.holidays: list[Holiday] = []
        self.raw_holidays: list[dict[str, Any]] = []

        # Runtime state (persisted)
        self.hvac_mode: str = HVAC_AUTO
        self.manual_temp: float = float(self.config[CONF_COMFORT])
        self.override_temp: float | None = None
        self.override_until: datetime | None = None
        self.boost_until: datetime | None = None
        self.vacation: bool = False

        # Volatile state
        self.decision: Decision | None = None
        self.next_switch: datetime | None = None
        self.window_sensor_open = False
        self.window_drop_until: datetime | None = None

        self._listeners: list[CALLBACK_TYPE] = []
        self._unsubs: list[CALLBACK_TYPE] = []
        self._window_timer: CALLBACK_TYPE | None = None
        self._lock = asyncio.Lock()
        self._desired: dict[str, tuple[str, float | None]] = {}
        self._sent: dict[str, tuple[tuple[str, float | None], datetime]] = {}
        self._own_contexts: deque[str] = deque(maxlen=50)
        self._detector = TemperatureDropDetector(float(self.config[CONF_DROP_THRESHOLD]))
        self._last_room_temp: float | None = None

        summer_start = summer_end = None
        try:
            summer_start = parse_day_month(self.config[CONF_SUMMER_START])
            summer_end = parse_day_month(self.config[CONF_SUMMER_END])
        except ValueError:
            _LOGGER.warning("%s: Ungültiger Sommerzeitraum, wird ignoriert", self.name)
        self._summer = (summer_start, summer_end)

    # ------------------------------------------------------------------ #
    # Properties
    # ------------------------------------------------------------------ #
    @property
    def name(self) -> str:
        return self.entry.title or self.config.get(CONF_NAME, "Heatplan")

    @property
    def climates(self) -> list[str]:
        return list(self.config[CONF_CLIMATES])

    @property
    def comfort(self) -> float:
        return float(self.config[CONF_COMFORT])

    @property
    def eco(self) -> float:
        return float(self.config[CONF_ECO])

    @property
    def window_open(self) -> bool:
        drop = self.window_drop_until is not None and self.window_drop_until > dt_util.utcnow()
        return self.window_sensor_open or drop

    @property
    def boost_active(self) -> bool:
        return self.boost_until is not None and self.boost_until > dt_util.utcnow()

    @property
    def summer_active(self) -> bool:
        start, end = self._summer
        if not self.config[CONF_SUMMER_ENABLED] or start is None or end is None:
            return False
        return in_day_month_range(dt_util.now().date(), start, end)

    @property
    def away(self) -> bool:
        entities = self.config[CONF_PRESENCE]
        if not entities:
            return False
        for entity_id in entities:
            state = self.hass.states.get(entity_id)
            # Unknown presence counts as "present" (fail-safe: stay warm)
            if state is None or state.state in (*_BAD_STATES, STATE_HOME, STATE_ON):
                return False
        return True

    @property
    def current_temperature(self) -> float | None:
        if sensor := self.config.get(CONF_TEMP_SENSOR):
            state = self.hass.states.get(sensor)
            return _float(state.state) if state else None
        values = [
            value
            for entity_id in self.climates
            if (state := self.hass.states.get(entity_id)) is not None
            and (value := _float(state.attributes.get("current_temperature"))) is not None
        ]
        return round(sum(values) / len(values), 1) if values else None

    @property
    def hvac_action(self) -> HVACAction:
        for entity_id in self.climates:
            state = self.hass.states.get(entity_id)
            if state and state.attributes.get(ATTR_HVAC_ACTION) == HVACAction.HEATING:
                return HVACAction.HEATING
        if self.decision is None or self.decision.temperature is None:
            return HVACAction.OFF
        return HVACAction.IDLE

    # ------------------------------------------------------------------ #
    # Lifecycle
    # ------------------------------------------------------------------ #
    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        try:
            self.schedule = parse_schedule(data.get("schedule", DEFAULT_SCHEDULE_RAW))
        except (ValueError, KeyError):
            _LOGGER.warning("%s: Gespeicherter Wochenplan ungültig, nutze Standard", self.name)
        try:
            self.holidays, self.raw_holidays = parse_holidays(
                data.get("holidays", []), dt_util.get_default_time_zone()
            )
        except ValueError:
            _LOGGER.warning("%s: Gespeicherte Urlaube ungültig, werden verworfen", self.name)
        runtime = data.get("runtime", {})
        if runtime.get("hvac_mode") in (HVAC_AUTO, HVAC_HEAT, HVAC_OFF):
            self.hvac_mode = runtime["hvac_mode"]
        if (value := _float(runtime.get("manual_temp"))) is not None:
            self.manual_temp = value
        self.override_temp = _float(runtime.get("override_temp"))
        self.override_until = _parse_dt(runtime.get("override_until"))
        self.boost_until = _parse_dt(runtime.get("boost_until"))
        self.vacation = bool(runtime.get("vacation", False))

    def _data_to_save(self) -> dict[str, Any]:
        return {
            "schedule": serialize_schedule(self.schedule),
            "holidays": self.raw_holidays,
            "runtime": {
                "hvac_mode": self.hvac_mode,
                "manual_temp": self.manual_temp,
                "override_temp": self.override_temp,
                "override_until": _iso(self.override_until),
                "boost_until": _iso(self.boost_until),
                "vacation": self.vacation,
            },
        }

    def _save(self) -> None:
        self._store.async_delay_save(self._data_to_save, 1)

    async def async_start(self) -> None:
        watched = [*self.climates, *self.config[CONF_PRESENCE]]
        if sensor := self.config.get(CONF_TEMP_SENSOR):
            watched.append(sensor)
        if watched:
            self._unsubs.append(
                async_track_state_change_event(self.hass, watched, self._on_state_change)
            )
        if self.config[CONF_WINDOW_SENSORS]:
            self._unsubs.append(
                async_track_state_change_event(
                    self.hass, self.config[CONF_WINDOW_SENSORS], self._on_window_change
                )
            )
        self._unsubs.append(
            async_track_time_interval(
                self.hass, self._on_interval, timedelta(seconds=UPDATE_INTERVAL_SECONDS)
            )
        )
        self.window_sensor_open = self._any_window_sensor_open()
        await self.async_update()

    async def async_stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        self._cancel_window_timer()
        await self._store.async_save(self._data_to_save())

    # ------------------------------------------------------------------ #
    # Listener handling for entities
    # ------------------------------------------------------------------ #
    @callback
    def async_add_listener(self, update_callback: CALLBACK_TYPE) -> CALLBACK_TYPE:
        self._listeners.append(update_callback)

        @callback
        def remove() -> None:
            self._listeners.remove(update_callback)

        return remove

    @callback
    def _notify(self) -> None:
        for update_callback in list(self._listeners):
            update_callback()

    @callback
    def _schedule_update(self) -> None:
        self.entry.async_create_task(self.hass, self.async_update())

    # ------------------------------------------------------------------ #
    # Event handlers
    # ------------------------------------------------------------------ #
    @callback
    def _on_interval(self, _now: datetime) -> None:
        self._schedule_update()

    @callback
    def _on_state_change(self, event: Event[EventStateChangedData]) -> None:
        entity_id = event.data["entity_id"]
        if entity_id in self.climates:
            self._check_manual_change(event)
        self._feed_drop_detector()
        self._schedule_update()

    def _any_window_sensor_open(self) -> bool:
        return any(
            (state := self.hass.states.get(entity_id)) is not None and state.state == STATE_ON
            for entity_id in self.config[CONF_WINDOW_SENSORS]
        )

    def _cancel_window_timer(self) -> None:
        if self._window_timer is not None:
            self._window_timer()
            self._window_timer = None

    @callback
    def _on_window_change(self, _event: Event[EventStateChangedData]) -> None:
        is_open = self._any_window_sensor_open()
        if not is_open:
            self._cancel_window_timer()
            if self.window_sensor_open:
                self.window_sensor_open = False
                self._schedule_update()
            return
        if self.window_sensor_open or self._window_timer is not None:
            return
        delay = int(self.config[CONF_WINDOW_DELAY])
        if delay <= 0:
            self.window_sensor_open = True
            self._schedule_update()
            return

        @callback
        def _delayed(_now: datetime) -> None:
            self._window_timer = None
            if self._any_window_sensor_open():
                self.window_sensor_open = True
                self._schedule_update()

        self._window_timer = async_call_later(self.hass, delay, _delayed)

    def _feed_drop_detector(self) -> None:
        if not self.config[CONF_DROP_DETECTION]:
            return
        temperature = self.current_temperature
        if temperature is None or temperature == self._last_room_temp:
            return
        self._last_room_temp = temperature
        now = dt_util.utcnow()
        if self._detector.add(now, temperature):
            _LOGGER.info("%s: Temperatursturz erkannt – Fenster offen angenommen", self.name)
            self.window_drop_until = now + timedelta(
                minutes=int(self.config[CONF_DROP_DURATION])
            )

    @callback
    def _check_manual_change(self, event: Event[EventStateChangedData]) -> None:
        """Adopt temperature changes made directly at a thermostat (like FRITZ!DECT)."""
        if not self.config[CONF_ADOPT_MANUAL] or self.hvac_mode == HVAC_OFF:
            return
        old, new = event.data["old_state"], event.data["new_state"]
        if old is None or new is None or old.state in _BAD_STATES or new.state in _BAD_STATES:
            return
        if new.state == HVACMode.OFF or new.context.id in self._own_contexts:
            return
        if self.decision is None or self.decision.temperature is None or self.window_open:
            return
        old_t = _float(old.attributes.get(ATTR_TEMPERATURE))
        new_t = _float(new.attributes.get(ATTR_TEMPERATURE))
        if old_t is None or new_t is None or abs(new_t - old_t) < 0.05:
            return
        desired = self._desired.get(new.entity_id)
        if desired is None or desired[0] != "temp" or desired[1] is None:
            return
        if abs(new_t - desired[1]) <= 0.25:
            return
        sent = self._sent.get(new.entity_id)
        if sent is not None and (dt_util.utcnow() - sent[1]).total_seconds() < 120:
            return  # late report of an earlier command, not a manual change
        _LOGGER.info(
            "%s: Manuelle Änderung an %s auf %.1f °C übernommen",
            self.name,
            new.entity_id,
            new_t,
        )
        self.boost_until = None
        if self.hvac_mode == HVAC_HEAT:
            self.manual_temp = new_t
        else:
            self._set_override(new_t)
        self._save()

    # ------------------------------------------------------------------ #
    # Core update
    # ------------------------------------------------------------------ #
    def _inputs(self) -> Inputs:
        return Inputs(
            now=dt_util.now(),
            hvac_mode=self.hvac_mode,
            schedule=self.schedule,
            comfort=self.comfort,
            eco=self.eco,
            manual_temp=self.manual_temp,
            override_temp=self.override_temp,
            override_until=self.override_until,
            boost_until=self.boost_until,
            boost_temp=float(self.config[CONF_BOOST_TEMP]),
            window_open=self.window_open,
            window_temp=float(self.config[CONF_WINDOW_TEMP]),
            summer_active=self.summer_active,
            vacation=self.vacation,
            vacation_temp=float(self.config[CONF_VACATION_TEMP]),
            holidays=self.holidays,
            away=self.away,
        )

    def _expire(self) -> None:
        now = dt_util.utcnow()
        changed = False
        if self.boost_until is not None and self.boost_until <= now:
            self.boost_until = None
            changed = True
        if self.override_until is not None and self.override_until <= now:
            self.override_temp = None
            self.override_until = None
            changed = True
        if self.window_drop_until is not None and self.window_drop_until <= now:
            self.window_drop_until = None
        if changed:
            self._save()

    async def async_update(self) -> None:
        async with self._lock:
            self._expire()
            self.decision = decide(self._inputs())
            self.next_switch = next_switch(self.schedule, dt_util.now())
            await self._apply(self.decision)
        self._notify()

    async def _apply(self, decision: Decision) -> None:
        now = dt_util.utcnow()
        for entity_id in self.climates:
            state = self.hass.states.get(entity_id)
            if state is None or state.state in _BAD_STATES:
                continue
            modes = state.attributes.get(ATTR_HVAC_MODES) or []
            current_t = _float(state.attributes.get(ATTR_TEMPERATURE))

            if decision.temperature is None and HVACMode.OFF in modes:
                desired: tuple[str, float | None] = ("off", None)
                needed = state.state != HVACMode.OFF
                service, data = "set_hvac_mode", {"hvac_mode": HVACMode.OFF}
            else:
                wanted = decision.temperature
                if wanted is None:  # cannot switch off → lowest temperature
                    wanted = _float(state.attributes.get(ATTR_MIN_TEMP)) or 5.0
                temp = self._fit(state.attributes, wanted)
                desired = ("temp", temp)
                data = {ATTR_TEMPERATURE: temp}
                needed = current_t is None or abs(current_t - temp) > 0.05
                if HVACMode.HEAT in modes and state.state != HVACMode.HEAT:
                    data["hvac_mode"] = HVACMode.HEAT
                    needed = True
                service = "set_temperature"

            self._desired[entity_id] = desired
            if not needed:
                continue
            sent = self._sent.get(entity_id)
            if (
                sent is not None
                and sent[0] == desired
                and (now - sent[1]).total_seconds() < RESEND_AFTER_SECONDS
            ):
                continue  # already sent, wait for the (possibly sleepy) device
            context = Context()
            self._own_contexts.append(context.id)
            self._sent[entity_id] = (desired, now)
            try:
                await self.hass.services.async_call(
                    CLIMATE_DOMAIN,
                    service,
                    {ATTR_ENTITY_ID: entity_id, **data},
                    blocking=True,
                    context=context,
                )
            except (HomeAssistantError, ValueError) as err:
                _LOGGER.warning("%s: Steuerung von %s fehlgeschlagen: %s", self.name, entity_id, err)

    @staticmethod
    def _fit(attributes: dict[str, Any], temperature: float) -> float:
        """Clamp to the thermostat's range and round to its step."""
        step = _float(attributes.get(ATTR_TARGET_TEMP_STEP)) or 0.5
        low = _float(attributes.get(ATTR_MIN_TEMP))
        high = _float(attributes.get(ATTR_MAX_TEMP))
        if low is not None:
            temperature = max(low, temperature)
        if high is not None:
            temperature = min(high, temperature)
        return round(round(temperature / step) * step, 2)

    # ------------------------------------------------------------------ #
    # Commands (from entities / websocket)
    # ------------------------------------------------------------------ #
    def _set_override(self, temperature: float) -> None:
        self.override_temp = temperature
        self.override_until = next_switch(self.schedule, dt_util.now())

    def _clear_override(self) -> None:
        self.override_temp = None
        self.override_until = None

    async def async_set_hvac_mode(self, mode: str) -> None:
        self.hvac_mode = mode
        if mode != HVAC_AUTO:
            self._clear_override()
        self._save()
        await self.async_update()

    async def async_set_temperature(self, temperature: float) -> None:
        self.boost_until = None
        if self.hvac_mode == HVAC_HEAT:
            self.manual_temp = temperature
        else:
            self.hvac_mode = HVAC_AUTO
            self._set_override(temperature)
        self._save()
        await self.async_update()

    async def async_set_preset(self, preset: str) -> None:
        if preset == "boost":
            await self.async_set_boost(True)
            return
        if preset == "away":
            await self.async_set_vacation(True)
            return
        self.boost_until = None
        self.vacation = False
        if preset in ("comfort", "eco"):
            temperature = self.comfort if preset == "comfort" else self.eco
            if self.hvac_mode == HVAC_HEAT:
                self.manual_temp = temperature
            else:
                self.hvac_mode = HVAC_AUTO
                self._set_override(temperature)
        else:  # none → back to schedule
            self._clear_override()
            if self.hvac_mode == HVAC_OFF:
                self.hvac_mode = HVAC_AUTO
        self._save()
        await self.async_update()

    async def async_set_boost(self, active: bool) -> None:
        self.boost_until = (
            dt_util.utcnow() + timedelta(minutes=int(self.config[CONF_BOOST_DURATION]))
            if active
            else None
        )
        if active and self.hvac_mode == HVAC_OFF:
            self.hvac_mode = HVAC_AUTO
        self._save()
        await self.async_update()

    async def async_set_vacation(self, active: bool) -> None:
        self.vacation = active
        if active:
            self._clear_override()
            self.boost_until = None
        self._save()
        await self.async_update()

    async def async_set_schedule(self, raw: Any) -> None:
        self.schedule = parse_schedule(raw)
        self._clear_override()
        self._save()
        await self.async_update()

    async def async_set_holidays(self, raw: Any) -> None:
        self.holidays, self.raw_holidays = parse_holidays(
            raw, dt_util.get_default_time_zone()
        )
        self._save()
        await self.async_update()
