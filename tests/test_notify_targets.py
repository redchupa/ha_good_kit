"""Notify target discovery for the config-flow dropdown and memo sending."""
from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace

CC = Path(__file__).resolve().parent.parent / "custom_components" / "ha_good_kit"

_spec = importlib.util.spec_from_file_location(
    "ha_good_kit_notify_targets", CC / "notify_targets.py"
)
assert _spec and _spec.loader
nt = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = nt
_spec.loader.exec_module(nt)


class _Services:
    def __init__(self, names):
        self.names = set(names)
        self.calls = []

    def async_services_for_domain(self, domain):
        return {n: object() for n in self.names} if domain == "notify" else {}

    def has_service(self, domain, name):
        return domain == "notify" and name in self.names

    async def async_call(self, domain, service, data, blocking=False):
        self.calls.append((domain, service, data))


class _States:
    def __init__(self, entities):
        self.entities = entities

    def async_entity_ids(self, domain):
        return [e for e in self.entities if e.startswith(f"{domain}.")]

    def get(self, entity_id):
        if entity_id not in self.entities:
            return None
        return SimpleNamespace(attributes={"friendly_name": self.entities[entity_id]})


def _hass(services=(), entities=None):
    return SimpleNamespace(services=_Services(services), states=_States(entities or {}))


def test_lists_services_and_entities_mobile_first() -> None:
    hass = _hass(
        ["send_message", "persistent_notification", "mobile_app_pixel", "notify"],
        {"notify.kitchen_display": "Kitchen display", "light.x": "x"},
    )
    opts = nt.list_notify_targets(hass)
    values = [o["value"] for o in opts]
    assert values[0] == "notify.mobile_app_pixel"
    assert "notify.send_message" not in values
    assert "notify.kitchen_display" in values
    assert "light.x" not in values
    label = next(o["label"] for o in opts if o["value"] == "notify.kitchen_display")
    assert label == "Kitchen display (notify.kitchen_display)"


def test_saved_value_kept_when_missing() -> None:
    hass = _hass([])
    opts = nt.list_notify_targets(hass, "notify.mobile_app_old_phone")
    assert opts == [
        {"value": "notify.mobile_app_old_phone", "label": "notify.mobile_app_old_phone (?)"}
    ]
    assert nt.list_notify_targets(hass, "bad value") == []


def test_send_legacy_service() -> None:
    hass = _hass(["mobile_app_pixel"])
    asyncio.run(nt.async_send_notify(hass, "notify.mobile_app_pixel", "hi", "T"))
    assert hass.services.calls == [
        ("notify", "mobile_app_pixel", {"message": "hi", "title": "T"})
    ]


def test_send_entity_uses_send_message() -> None:
    hass = _hass(["send_message"], {"notify.kitchen_display": "Kitchen"})
    asyncio.run(nt.async_send_notify(hass, "notify.kitchen_display", "hi", "T"))
    assert hass.services.calls == [
        (
            "notify",
            "send_message",
            {"entity_id": "notify.kitchen_display", "message": "hi", "title": "T"},
        )
    ]


def test_send_missing_target_raises() -> None:
    hass = _hass([])
    try:
        asyncio.run(nt.async_send_notify(hass, "notify.nope", "hi", "T"))
    except LookupError:
        pass
    else:
        raise AssertionError("expected LookupError")
    assert nt.resolve_notify_target(hass, "notify.send_message") is None
