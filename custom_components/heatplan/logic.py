"""Pure scheduling logic for Heatplan (no Home Assistant imports, unit-testable)."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, tzinfo
from typing import Any

DAYS: tuple[str, ...] = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
MINUTES_PER_DAY = 1440

# Operating modes (also used as sensor states)
MODE_OFF = "off"
MODE_WINDOW = "window_open"
MODE_BOOST = "boost"
MODE_MANUAL = "manual"
MODE_OVERRIDE = "override"
MODE_SUMMER = "summer"
MODE_HOLIDAY = "holiday"
MODE_VACATION = "vacation"
MODE_AWAY = "away"
MODE_COMFORT = "comfort"
MODE_ECO = "eco"

ALL_MODES: list[str] = [
    MODE_COMFORT,
    MODE_ECO,
    MODE_OVERRIDE,
    MODE_MANUAL,
    MODE_BOOST,
    MODE_WINDOW,
    MODE_HOLIDAY,
    MODE_VACATION,
    MODE_AWAY,
    MODE_SUMMER,
    MODE_OFF,
]

Period = tuple[int, int]
Schedule = dict[str, list[Period]]

DEFAULT_SCHEDULE_RAW: dict[str, list[dict[str, str]]] = {
    **{
        day: [{"start": "06:00", "end": "08:00"}, {"start": "16:00", "end": "22:00"}]
        for day in ("mon", "tue", "wed", "thu", "fri")
    },
    **{day: [{"start": "07:00", "end": "23:00"}] for day in ("sat", "sun")},
}


# --------------------------------------------------------------------------- #
# Weekly schedule
# --------------------------------------------------------------------------- #
def parse_hhmm(value: str) -> int:
    """Parse 'HH:MM' (00:00 … 24:00) into minutes since midnight."""
    try:
        hours_s, minutes_s = str(value).strip().split(":")
        hours, minutes = int(hours_s), int(minutes_s)
    except (ValueError, AttributeError) as err:
        raise ValueError(f"Ungültige Uhrzeit: {value!r}") from err
    if not 0 <= minutes < 60 or not 0 <= hours <= 24 or (hours == 24 and minutes):
        raise ValueError(f"Ungültige Uhrzeit: {value!r}")
    return hours * 60 + minutes


def format_hhmm(minutes: int) -> str:
    """Format minutes since midnight as 'HH:MM'."""
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def normalize_periods(periods: list[Period]) -> list[Period]:
    """Validate, sort and merge overlapping/adjacent periods."""
    result: list[Period] = []
    for start, end in sorted(periods):
        if not 0 <= start < end <= MINUTES_PER_DAY:
            raise ValueError(
                f"Ungültiger Zeitraum {format_hhmm(start)}–{format_hhmm(end)}"
            )
        if result and start <= result[-1][1]:
            result[-1] = (result[-1][0], max(result[-1][1], end))
        else:
            result.append((start, end))
    return result


def parse_schedule(raw: Any) -> Schedule:
    """Parse {'mon': [{'start': 'HH:MM', 'end': 'HH:MM'}, …], …}."""
    if not isinstance(raw, dict):
        raise ValueError("Wochenplan muss ein Objekt sein")
    schedule: Schedule = {}
    for day in DAYS:
        entries = raw.get(day, [])
        if not isinstance(entries, list):
            raise ValueError(f"Ungültige Einträge für {day}")
        periods: list[Period] = []
        for entry in entries:
            if not isinstance(entry, dict):
                raise ValueError(f"Ungültiger Eintrag für {day}")
            periods.append((parse_hhmm(entry["start"]), parse_hhmm(entry["end"])))
        schedule[day] = normalize_periods(periods)
    return schedule


def serialize_schedule(schedule: Schedule) -> dict[str, list[dict[str, str]]]:
    """Inverse of parse_schedule."""
    return {
        day: [
            {"start": format_hhmm(start), "end": format_hhmm(end)}
            for start, end in schedule.get(day, [])
        ]
        for day in DAYS
    }


def is_comfort(schedule: Schedule, when: datetime) -> bool:
    """Return True if the schedule demands comfort temperature at `when` (local)."""
    minute = when.hour * 60 + when.minute
    return any(
        start <= minute < end for start, end in schedule.get(DAYS[when.weekday()], [])
    )


def _at(day: date, minutes: int, tz: tzinfo | None) -> datetime:
    return datetime.combine(day, time(0), tzinfo=tz) + timedelta(minutes=minutes)


def next_switch(schedule: Schedule, now: datetime) -> datetime | None:
    """Return the next point in time at which comfort/eco changes, or None."""
    current = is_comfort(schedule, now)
    today = now.date()
    for offset in range(8):
        day = today + timedelta(days=offset)
        bounds = {0}
        for start, end in schedule.get(DAYS[day.weekday()], []):
            bounds.update((start, end))
        for minutes in sorted(bounds):
            candidate = _at(day, minutes, now.tzinfo)
            if candidate <= now:
                continue
            if is_comfort(schedule, candidate) != current:
                return candidate
    return None


# --------------------------------------------------------------------------- #
# Holidays and summer period
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Holiday:
    """A holiday period with its own temperature."""

    name: str
    start: datetime
    end: datetime
    temperature: float


def parse_holidays(raw: Any, tz: tzinfo) -> tuple[list[Holiday], list[dict[str, Any]]]:
    """Parse and validate holidays. Returns (holidays, normalized raw data)."""
    if not isinstance(raw, list):
        raise ValueError("Urlaubsliste muss eine Liste sein")
    holidays: list[Holiday] = []
    normalized: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("Ungültiger Urlaubseintrag")
        name = str(item.get("name", "")).strip()
        try:
            start = datetime.fromisoformat(str(item["start"]))
            end = datetime.fromisoformat(str(item["end"]))
            temperature = float(item["temperature"])
        except (KeyError, ValueError, TypeError) as err:
            raise ValueError(f"Ungültiger Urlaubseintrag {name!r}") from err
        start = start.replace(tzinfo=tz, second=0, microsecond=0)
        end = end.replace(tzinfo=tz, second=0, microsecond=0)
        if end <= start:
            raise ValueError(f"Urlaub {name!r}: Ende liegt vor dem Beginn")
        if not 4 <= temperature <= 35:
            raise ValueError(f"Urlaub {name!r}: Temperatur außerhalb 4–35 °C")
        holidays.append(Holiday(name, start, end, temperature))
        normalized.append(
            {
                "name": name,
                "start": start.strftime("%Y-%m-%dT%H:%M"),
                "end": end.strftime("%Y-%m-%dT%H:%M"),
                "temperature": temperature,
            }
        )
    order = sorted(range(len(holidays)), key=lambda i: holidays[i].start)
    return [holidays[i] for i in order], [normalized[i] for i in order]


def active_holiday(holidays: list[Holiday], now: datetime) -> Holiday | None:
    """Return the holiday active at `now`, if any."""
    for holiday in holidays:
        if holiday.start <= now < holiday.end:
            return holiday
    return None


def parse_day_month(value: str) -> tuple[int, int]:
    """Parse 'TT.MM' into (month, day)."""
    try:
        day_s, month_s = str(value).strip().rstrip(".").split(".")
        day, month = int(day_s), int(month_s)
        date(2024, month, day)  # leap year: allows 29.02
    except ValueError as err:
        raise ValueError(f"Ungültiges Datum: {value!r}") from err
    return month, day


def in_day_month_range(day: date, start: tuple[int, int], end: tuple[int, int]) -> bool:
    """Check if `day` lies within start..end (inclusive), wrapping over new year."""
    key = (day.month, day.day)
    if start <= end:
        return start <= key <= end
    return key >= start or key <= end


# --------------------------------------------------------------------------- #
# Window detection via temperature drop
# --------------------------------------------------------------------------- #
class TemperatureDropDetector:
    """Detects a sudden temperature drop (open window)."""

    def __init__(self, threshold: float, window: timedelta = timedelta(minutes=10)):
        self.threshold = threshold
        self.window = window
        self._samples: deque[tuple[datetime, float]] = deque()

    def add(self, now: datetime, temperature: float) -> bool:
        """Add a sample. Returns True when a drop ≥ threshold was detected."""
        while self._samples and now - self._samples[0][0] > self.window:
            self._samples.popleft()
        if self._samples and self._samples[-1][1] == temperature:
            return False
        self._samples.append((now, temperature))
        peak = max(value for _, value in self._samples)
        if peak - temperature >= self.threshold:
            self._samples.clear()
            return True
        return False


# --------------------------------------------------------------------------- #
# Decision
# --------------------------------------------------------------------------- #
@dataclass
class Inputs:
    """All inputs for deciding on the room's target temperature."""

    now: datetime
    hvac_mode: str  # "auto" | "heat" | "off"
    schedule: Schedule
    comfort: float
    eco: float
    manual_temp: float
    override_temp: float | None = None
    override_until: datetime | None = None
    boost_until: datetime | None = None
    boost_temp: float = 30.0
    window_open: bool = False
    window_temp: float = 0.0  # 0 = switch off
    summer_active: bool = False
    vacation: bool = False
    vacation_temp: float = 16.0
    holidays: list[Holiday] = field(default_factory=list)
    away: bool = False


@dataclass(frozen=True)
class Decision:
    """Result: what the thermostats should do. temperature None means OFF."""

    mode: str
    temperature: float | None
    until: datetime | None = None


def decide(i: Inputs) -> Decision:
    """Compute the target state. Order defines priority."""
    now = i.now
    if i.hvac_mode == "off":
        return Decision(MODE_OFF, None)
    if i.window_open:
        return Decision(MODE_WINDOW, i.window_temp or None)
    if i.boost_until is not None and i.boost_until > now:
        return Decision(MODE_BOOST, i.boost_temp, i.boost_until)
    if i.hvac_mode == "heat":
        return Decision(MODE_MANUAL, i.manual_temp)
    if i.override_temp is not None and (
        i.override_until is None or i.override_until > now
    ):
        return Decision(MODE_OVERRIDE, i.override_temp, i.override_until)
    if i.summer_active:
        return Decision(MODE_SUMMER, None)
    if (holiday := active_holiday(i.holidays, now)) is not None:
        return Decision(MODE_HOLIDAY, holiday.temperature, holiday.end)
    if i.vacation:
        return Decision(MODE_VACATION, i.vacation_temp)
    if i.away:
        return Decision(MODE_AWAY, i.eco)
    comfort = is_comfort(i.schedule, now)
    return Decision(
        MODE_COMFORT if comfort else MODE_ECO,
        i.comfort if comfort else i.eco,
        next_switch(i.schedule, now),
    )
