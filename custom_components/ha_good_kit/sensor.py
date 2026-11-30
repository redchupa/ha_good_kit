"""Sensor entities for Good Tools Kit."""
from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, INTEGRATION_NAME
from .coordinator import GoodToolsCoordinator


def _device_info(entry: ConfigEntry) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=INTEGRATION_NAME,
        manufacturer="redchupa",
        model="Good Tools Kit",
        entry_type=DeviceEntryType.SERVICE,
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: GoodToolsCoordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    async_add_entities(
        [
            GoodToolsClipboardSensor(coordinator, entry),
            GoodToolsFeedsSensor(coordinator, entry),
        ]
    )


class GoodToolsClipboardSensor(CoordinatorEntity[GoodToolsCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "clipboard_notes"
    _attr_icon = "mdi:clipboard-text-multiple-outline"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: GoodToolsCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_clipboard_notes"
        self._attr_device_info = _device_info(entry)

    @property
    def native_value(self) -> int:
        return int((self.coordinator.data or {}).get("clipboard_total", 0))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "pinned": int((self.coordinator.data or {}).get("clipboard_pinned", 0)),
        }


class GoodToolsFeedsSensor(CoordinatorEntity[GoodToolsCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "saved_feeds"
    _attr_icon = "mdi:rss-box"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: GoodToolsCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_saved_feeds"
        self._attr_device_info = _device_info(entry)

    @property
    def native_value(self) -> int:
        return int((self.coordinator.data or {}).get("feeds_total", 0))
