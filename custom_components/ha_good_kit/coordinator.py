"""Coordinator holding Good Tools Kit store, outbound pacing, and local metrics."""
from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
from pathlib import Path
import re
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import (
    CONF_ALLOW_LAN_TOOLS,
    CONF_ALLOW_NETWORK_TOOLS,
    CONF_ALLOW_TEMPLATE_EVAL,
    CONF_DEFAULT_THEME,
    CONF_NOTIFY_SERVICE,
    DATA_SUBDIR,
    DOMAIN,
)
from .outbound import CachedLookup, OutboundPolicy, RouteBudget
from .storage import DEFAULT_FEEDS, GoodToolsStore

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

_LOGGER = logging.getLogger(__name__)
NOTIFY_SERVICE_RE = re.compile(r"^notify\.mobile_app_[a-z0-9_]+$")


def _build_dns_resolver() -> Any:
    import dns.asyncresolver  # noqa: PLC0415

    resolver = dns.asyncresolver.Resolver()
    resolver.timeout = 2.0
    resolver.lifetime = 4.0
    return resolver


class GoodToolsCoordinator(DataUpdateCoordinator[dict[str, int]]):
    """Coordinates local storage metrics and runtime security/rate-limit policies."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=60),
        )
        self.entry = entry
        merged = {**entry.data, **entry.options}
        self.allow_network_tools = bool(merged.get(CONF_ALLOW_NETWORK_TOOLS, True))
        self.allow_lan_tools = bool(merged.get(CONF_ALLOW_LAN_TOOLS, False))
        self.allow_template_eval = bool(merged.get(CONF_ALLOW_TEMPLATE_EVAL, False))
        raw_notify = str(merged.get(CONF_NOTIFY_SERVICE, "") or "").strip()
        self.notify_service = raw_notify if NOTIFY_SERVICE_RE.fullmatch(raw_notify) else ""
        self.default_theme = str(merged.get(CONF_DEFAULT_THEME, "system") or "system")

        data_dir = Path(hass.config.path(DATA_SUBDIR))
        self.store = GoodToolsStore(
            data_dir,
            default_theme=self.default_theme,
            run_blocking=hass.async_add_executor_job,
        )
        self.outbound = OutboundPolicy()
        self.public_budget = RouteBudget(max_active=6, per_minute=30)
        self.lan_budget = RouteBudget(max_active=4, per_minute=30)
        self.ha_budget = RouteBudget(max_active=2, per_minute=24)

        self.ip_lookup = CachedLookup(15 * 60)
        self.rate_lookup = CachedLookup(6 * 3600)
        self.feed_lookups = {f["url"]: CachedLookup(10 * 60) for f in DEFAULT_FEEDS}
        self._dns_resolver: Any = None
        self._dns_resolver_lock = asyncio.Lock()

    async def async_get_dns_resolver(self) -> Any:
        """Return a shared dnspython resolver, built off the event loop.

        Creating ``dns.asyncresolver.Resolver`` reads /etc/resolv.conf, which is
        blocking file I/O, so it is built once in the executor and reused.
        """
        if self._dns_resolver is not None:
            return self._dns_resolver
        async with self._dns_resolver_lock:
            if self._dns_resolver is None:
                self._dns_resolver = await self.hass.async_add_executor_job(
                    _build_dns_resolver
                )
        return self._dns_resolver

    async def _async_update_data(self) -> dict[str, int]:
        return await self.hass.async_add_executor_job(self.store.summary_counts_sync)
