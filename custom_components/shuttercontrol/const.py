"""Constants of the shuttercontrol integration."""
from __future__ import annotations

DOMAIN = "shuttercontrol"
CONF_CONFIG = "config"
SIGNAL_UPDATE = "shuttercontrol_update_{}"
STORAGE_VERSION = 1
PLATFORMS = ["binary_sensor", "button", "sensor", "switch"]

SHUTTER_STATES = [
    "none",
    "up",
    "down",
    "middle",
    "Xmas",
    "sunProtect",
    "manu_sunProtect",
    "OpenInSunProtect",
    "Manu_Mode",
    "triggered",
    "triggered_Tilted",
    "wind1",
    "wind2",
    "rain",
    "frost",
    "fire",
]
