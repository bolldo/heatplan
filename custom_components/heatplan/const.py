"""Constants for Heatplan."""

from __future__ import annotations

DOMAIN = "heatplan"
VERSION = "0.1.0"

URL_BASE = "/heatplan_static"
PANEL_URL_PATH = "heatplan"
PANEL_TITLE = "Heizplan"
PANEL_ICON = "mdi:radiator"

STORAGE_VERSION = 1

CONF_NAME = "name"
CONF_CLIMATES = "climate_entities"
CONF_TEMP_SENSOR = "temperature_sensor"
CONF_COMFORT = "comfort_temperature"
CONF_ECO = "eco_temperature"
CONF_BOOST_TEMP = "boost_temperature"
CONF_BOOST_DURATION = "boost_duration"
CONF_VACATION_TEMP = "vacation_temperature"
CONF_WINDOW_SENSORS = "window_sensors"
CONF_WINDOW_DELAY = "window_delay"
CONF_WINDOW_TEMP = "window_temperature"
CONF_DROP_DETECTION = "drop_detection"
CONF_DROP_THRESHOLD = "drop_threshold"
CONF_DROP_DURATION = "drop_duration"
CONF_PRESENCE = "presence_entities"
CONF_SUMMER_ENABLED = "summer_enabled"
CONF_SUMMER_START = "summer_start"
CONF_SUMMER_END = "summer_end"
CONF_ADOPT_MANUAL = "adopt_manual_changes"

DEFAULTS: dict[str, object] = {
    CONF_CLIMATES: [],
    CONF_TEMP_SENSOR: None,
    CONF_COMFORT: 21.0,
    CONF_ECO: 17.0,
    CONF_BOOST_TEMP: 30.0,
    CONF_BOOST_DURATION: 30,  # minutes
    CONF_VACATION_TEMP: 16.0,
    CONF_WINDOW_SENSORS: [],
    CONF_WINDOW_DELAY: 30,  # seconds
    CONF_WINDOW_TEMP: 0.0,  # 0 = off
    CONF_DROP_DETECTION: False,
    CONF_DROP_THRESHOLD: 1.0,  # Kelvin within 10 minutes
    CONF_DROP_DURATION: 15,  # minutes
    CONF_PRESENCE: [],
    CONF_SUMMER_ENABLED: False,
    CONF_SUMMER_START: "15.05",
    CONF_SUMMER_END: "15.09",
    CONF_ADOPT_MANUAL: True,
}

UPDATE_INTERVAL_SECONDS = 30
RESEND_AFTER_SECONDS = 600
