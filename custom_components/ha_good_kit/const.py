"""Constants for Good Tools Kit."""
from __future__ import annotations

DOMAIN = "ha_good_kit"
INTEGRATION_NAME = "Good Tools Kit"
APP_VERSION = "1.0.9"

CONF_ALLOW_NETWORK_TOOLS = "allow_network_tools"
CONF_ALLOW_LAN_TOOLS = "allow_lan_tools"
CONF_ALLOW_TEMPLATE_EVAL = "allow_template_eval"
CONF_NOTIFY_SERVICE = "notify_service"
CONF_DEFAULT_THEME = "default_theme"

DEFAULT_THEMES = (
    "system",
    "light",
    "dark",
    "ha-blue",
    "sunset",
    "lavender",
    "peach-cute",
    "mint-cream",
    "sakura",
    "ocean",
    "forest",
    "rose-dark",
    "aurora",
    "cyberpunk",
    "mecha-bot",
)

PANEL_URL = "ha-good-kit"
PANEL_TITLE = "Good Tools Kit"
PANEL_ICON = "mdi:toolbox-outline"
API_PREFIX = "/api/ha_good_kit"
STATIC_PANEL_URL = "/api/ha_good_kit_panel"

DATA_SUBDIR = ".storage/ha_good_kit"
USER_AGENT = "Good-Tools-Kit/1.0 (+https://github.com/redchupa/ha_good_kit)"
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
FETCH_TIMEOUT_SECONDS = 10.0
