"""Diagnostics support for Good Tools Kit."""
from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_NOTIFY_SERVICE, DOMAIN

TO_REDACT = {CONF_NOTIFY_SERVICE, "token", "password", "cookie"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    ed = hass.data.get(DOMAIN, {}).get(entry.entry_id, {})
    coord = ed.get("coordinator")
    return {
        "entry": {
            "entry_id": entry.entry_id,
            "title": entry.title,
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "counts": dict(coord.data or {}) if coord else {},
        "recovered": sorted(coord.store.recovered) if coord else [],
    }
