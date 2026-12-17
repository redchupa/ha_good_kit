"""Custom port list check and ping."""
from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path
import sys
import types

import pytest

ROOT = Path(__file__).resolve().parent.parent
CC = ROOT / "custom_components" / "ha_good_kit"


def _load_mod(name: str):
    pkg = "ha_good_kit_lanpkg"
    if pkg not in sys.modules:
        stub = types.ModuleType(pkg)
        stub.__path__ = [str(CC)]
        sys.modules[pkg] = stub
    full = f"{pkg}.{name}"
    if full in sys.modules:
        return sys.modules[full]
    spec = importlib.util.spec_from_file_location(full, CC / f"{name}.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[full] = mod
    spec.loader.exec_module(mod)
    return mod


lan = _load_mod("lan")


def test_parse_ports_accepts_lists_and_ranges() -> None:
    assert lan.parse_ports([22, "80"]) == [22, 80]
    assert lan.parse_ports("22, 80 443;8000-8002") == [22, 80, 443, 8000, 8001, 8002]
    assert lan.parse_ports("80,80,79-81") == [80, 79, 81]
    assert len(lan.parse_ports("1-100")) == 100


@pytest.mark.parametrize("bad", ["", [], "http", "0", "70000", "90-80", "1-101", [1.5], None])
def test_parse_ports_rejects_bad_input(bad) -> None:
    with pytest.raises(ValueError):
        lan.parse_ports(bad)


@pytest.mark.asyncio
async def test_check_tcp_ports_rejects_public_and_loopback_hosts() -> None:
    with pytest.raises(ValueError, match="LAN"):
        await lan.check_tcp_ports("8.8.8.8", [53])
    with pytest.raises(ValueError, match="LAN"):
        await lan.check_tcp_ports("127.0.0.1", [80])


@pytest.mark.asyncio
async def test_check_tcp_ports_reports_open_and_closed(monkeypatch) -> None:
    monkeypatch.setattr(lan, "is_lan_address", lambda ip: ip == "127.0.0.1")

    async def _handle(reader, writer):
        writer.close()

    server = await asyncio.start_server(_handle, "127.0.0.1", 0)
    open_port = server.sockets[0].getsockname()[1]
    closed = await asyncio.start_server(_handle, "127.0.0.1", 0)
    closed_port = closed.sockets[0].getsockname()[1]
    closed.close()
    await closed.wait_closed()
    try:
        res = await lan.check_tcp_ports("127.0.0.1", f"{open_port}, {closed_port}", 1000)
    finally:
        server.close()
        await server.wait_closed()
    assert res["openCount"] == 1
    assert [(r["port"], r["open"]) for r in res["results"]] == [(open_port, True), (closed_port, False)]


def test_parse_ping_output_busybox_and_iputils() -> None:
    busybox = (
        "PING 1.1.1.1 (1.1.1.1): 56 data bytes\n"
        "64 bytes from 1.1.1.1: seq=0 ttl=57 time=3.123 ms\n"
        "64 bytes from 1.1.1.1: seq=2 ttl=57 time=4.5 ms\n"
    )
    replies = lan.parse_ping_output(busybox, 3)
    assert [r["timeMs"] for r in replies] == [3.123, None, 4.5]
    assert replies[0]["ttl"] == 57
    iputils = "64 bytes from 192.168.1.1: icmp_seq=1 ttl=64 time=0.51 ms\n"
    assert [r["timeMs"] for r in lan.parse_ping_output(iputils, 2)] == [0.51, None]
    s = lan.summarize_ping("one", "1.1.1.1", "system", replies)
    assert (s["sent"], s["received"], s["lossPct"], s["minMs"], s["maxMs"]) == (3, 2, 33, 3.123, 4.5)
    lost = lan.summarize_ping("x", "10.0.0.9", "icmp", lan.parse_ping_output("", 2))
    assert (lost["received"], lost["lossPct"], lost["avgMs"]) == (0, 100, None)


@pytest.mark.asyncio
async def test_ping_rejects_non_unicast_and_options() -> None:
    assert lan.is_pingable_address("8.8.8.8")
    assert lan.is_pingable_address("192.168.1.1")
    for bad in ("0.0.0.0", "224.0.0.1", "255.255.255.255", "ff02::1", "::"):
        assert not lan.is_pingable_address(bad)
    with pytest.raises(ValueError):
        await lan.ping_host("-c")
    with pytest.raises(ValueError, match="핑을 보낼 수 없는"):
        await lan.ping_host("224.0.0.1")


@pytest.mark.asyncio
async def test_ping_loopback() -> None:
    try:
        res = await lan.ping_host("127.0.0.1", 2, 1.0)
    except ValueError as exc:
        if str(exc) == lan.PING_UNAVAILABLE_MSG:
            pytest.skip("no ICMP socket or ping binary here")
        raise
    assert res["sent"] == 2
    assert res["received"] >= 1
    assert res["method"] in ("icmp", "system")


@pytest.mark.asyncio
async def test_ping_binary_lookup_runs_in_executor(monkeypatch) -> None:
    """shutil.which walks PATH on disk, so it must not run on the event loop."""
    calls = []

    async def fake_run_blocking(func, *args):
        calls.append((func, args))
        return None

    monkeypatch.setattr(lan, "run_blocking", fake_run_blocking)
    monkeypatch.setattr(lan.shutil, "which", lambda name: pytest.fail("which called on the loop"))
    with pytest.raises(lan.PingUnavailable):
        await lan._ping_system("127.0.0.1", 1, 1.0)
    assert calls == [(lan.shutil.which, ("ping",))]
