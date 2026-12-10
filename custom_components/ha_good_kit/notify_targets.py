"""Discover and call the notify targets that exist in Home Assistant.

Two kinds of target share the ``notify.<name>`` spelling:

* legacy notify services (``notify.mobile_app_phone`` and friends), called as
  ``notify.<name>``;
* notify entities (``notify.some_device``), called through
  ``notify.send_message`` with ``entity_id``.

The stored config value stays ``notify.<name>`` so entries created before the
dropdown existed keep working. When a name is both a service and an entity,
the legacy service wins, which matches the old behaviour.
"""
from __future__ import annotations

import re
from typing import Any

NOTIFY_DOMAIN = "notify"
NOTIFY_TARGET_RE = re.compile(r"^notify\.[a-z0-9_]+$")
# Entity-platform service, not a target on its own.
_EXCLUDED_SERVICES = frozenset({"send_message"})

KIND_SERVICE = "service"
KIND_ENTITY = "entity"


def _legacy_services(hass: Any) -> list[str]:
    services = hass.services.async_services_for_domain(NOTIFY_DOMAIN) or {}
    return sorted(name for name in services if name not in _EXCLUDED_SERVICES)


def _notify_entities(hass: Any) -> list[str]:
    return sorted(hass.states.async_entity_ids(NOTIFY_DOMAIN))


def _sort_key(value: str) -> tuple[int, str]:
    # Mobile app targets first: they are what the memo feature is meant for.
    return (0 if value.startswith("notify.mobile_app_") else 1, value)


def list_notify_targets(hass: Any, current: str = "") -> list[dict[str, str]]:
    """Return SelectSelector options for every notify target in HA.

    ``current`` (the value already saved) is kept in the list even when it is
    not found right now, e.g. while the phone's integration is still loading,
    so opening the options flow never silently drops it.
    """
    options: dict[str, str] = {}
    for name in _legacy_services(hass):
        value = f"{NOTIFY_DOMAIN}.{name}"
        if NOTIFY_TARGET_RE.fullmatch(value):
            options[value] = value
    for entity_id in _notify_entities(hass):
        if entity_id in options or not NOTIFY_TARGET_RE.fullmatch(entity_id):
            continue
        state = hass.states.get(entity_id)
        friendly = ""
        if state is not None:
            friendly = str(state.attributes.get("friendly_name") or "").strip()
        options[entity_id] = f"{friendly} ({entity_id})" if friendly else entity_id
    current = (current or "").strip()
    if current and current not in options and NOTIFY_TARGET_RE.fullmatch(current):
        options[current] = f"{current} (?)"
    return [
        {"value": value, "label": options[value]}
        for value in sorted(options, key=_sort_key)
    ]


def resolve_notify_target(hass: Any, target: str) -> str | None:
    """Return KIND_SERVICE / KIND_ENTITY for ``target``, or None if missing."""
    if not NOTIFY_TARGET_RE.fullmatch(target or ""):
        return None
    name = target.split(".", 1)[1]
    if name not in _EXCLUDED_SERVICES and hass.services.has_service(NOTIFY_DOMAIN, name):
        return KIND_SERVICE
    if hass.states.get(target) is not None:
        return KIND_ENTITY
    return None


async def async_send_notify(hass: Any, target: str, message: str, title: str) -> None:
    """Send ``message`` to ``target``, whichever kind of target it is."""
    kind = resolve_notify_target(hass, target)
    if kind == KIND_SERVICE:
        await hass.services.async_call(
            NOTIFY_DOMAIN,
            target.split(".", 1)[1],
            {"message": message, "title": title},
            blocking=True,
        )
        return
    if kind == KIND_ENTITY:
        await hass.services.async_call(
            NOTIFY_DOMAIN,
            "send_message",
            {"entity_id": target, "message": message, "title": title},
            blocking=True,
        )
        return
    raise LookupError(f"notify target not found: {target}")
