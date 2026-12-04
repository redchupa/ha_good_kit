"""The DNS tool must not build a resolver (reads /etc/resolv.conf) on the event loop."""
from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path
import sys
import types
from unittest.mock import MagicMock

import pytest

ROOT = Path(__file__).resolve().parent.parent
CC = ROOT / "custom_components" / "ha_good_kit"


def test_views_never_construct_resolver_inline() -> None:
    src = (CC / "views.py").read_text(encoding="utf-8")
    assert "asyncresolver.Resolver(" not in src
    assert "coord.async_get_dns_resolver()" in src


@pytest.mark.asyncio
async def test_resolver_built_once_in_executor(monkeypatch) -> None:
    pytest.importorskip("homeassistant")
    built = []

    class _Resolver:
        def __init__(self) -> None:
            built.append(1)

    fake_dns = types.ModuleType("dns")
    fake_async = types.ModuleType("dns.asyncresolver")
    fake_async.Resolver = _Resolver
    fake_dns.asyncresolver = fake_async
    monkeypatch.setitem(sys.modules, "dns", fake_dns)
    monkeypatch.setitem(sys.modules, "dns.asyncresolver", fake_async)

    pkg = "ha_good_kit_testpkg"
    if pkg not in sys.modules:
        stub = types.ModuleType(pkg)
        stub.__path__ = [str(CC)]
        sys.modules[pkg] = stub
    spec = importlib.util.spec_from_file_location(f"{pkg}.coordinator", CC / "coordinator.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[f"{pkg}.coordinator"] = mod
    spec.loader.exec_module(mod)

    coord = mod.GoodToolsCoordinator.__new__(mod.GoodToolsCoordinator)
    coord._dns_resolver = None
    coord._dns_resolver_lock = asyncio.Lock()
    executor_calls = []

    async def _executor(func, *args):
        executor_calls.append(func)
        return func(*args)

    coord.hass = MagicMock()
    coord.hass.async_add_executor_job = _executor

    first, second = await asyncio.gather(
        coord.async_get_dns_resolver(), coord.async_get_dns_resolver()
    )
    assert first is second
    assert built == [1]
    assert executor_calls == [mod._build_dns_resolver]
    assert first.timeout == 2.0 and first.lifetime == 4.0
