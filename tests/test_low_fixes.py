"""RSS DTD refusal, shared lookups, single-slot SSL check, executor use."""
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
    pkg = "ha_good_kit_lowpkg"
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


RSS = """<?xml version="1.0"?>{doctype}
<rss version="0.91"><channel><title>T</title><link>https://example.com/</link>
<item><title>A</title><link>https://example.com/a</link></item></channel></rss>"""


def test_rss_drops_plain_doctype_but_refuses_entities() -> None:
    rss = _load_mod("rss_parser")
    plain = RSS.format(
        doctype='\n<!DOCTYPE rss PUBLIC "-//Netscape Communications//DTD RSS 0.91//EN" '
        '"http://my.netscape.com/publish/formats/rss-0.91.dtd">'
    )
    assert rss.parse_feed_xml(plain, "https://example.com/feed")["items"][0]["title"] == "A"
    evil = RSS.format(doctype='\n<!DOCTYPE r [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]>')
    with pytest.raises(ValueError):
        rss.parse_feed_xml(evil, "https://example.com/feed")


@pytest.mark.asyncio
async def test_cached_lookup_runs_loader_once_for_concurrent_callers() -> None:
    outbound = _load_mod("outbound")
    lookup = outbound.CachedLookup(60)
    calls = 0

    async def loader():
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.05)
        return {"ok": calls}

    results = await asyncio.gather(*(lookup.get(loader) for _ in range(5)))
    assert calls == 1
    assert all(r == {"ok": 1} for r in results)


@pytest.mark.asyncio
async def test_ssl_check_fetches_headers_in_the_same_outbound_slot(monkeypatch) -> None:
    lan = _load_mod("lan")
    outbound = _load_mod("outbound")

    async def fake_resolve(url):
        return None, None, "93.184.216.34"

    async def fake_head(url, pinned, **kwargs):
        assert pinned == "93.184.216.34"
        return {"status": 200, "headers": {"strict-transport-security": "max-age=1"}}

    async def fake_sleep(_s):
        return None

    monkeypatch.setattr(lan, "resolve_public_target", fake_resolve)
    monkeypatch.setattr(lan, "request_public_single", fake_head)
    monkeypatch.setattr(lan.asyncio, "sleep", fake_sleep)

    executor_calls = []

    async def run_blocking(func, *args):
        executor_calls.append(func.__name__)
        return {"host": args[0], "port": args[2]}

    policy = outbound.OutboundPolicy(gap=10.0, first_wait=0.0)
    res = await lan.inspect_ssl("example.com", 443, policy, run_blocking)
    assert executor_calls == ["_inspect_tls_sync"]
    assert res["httpStatus"] == 200
    assert res["securityHeaders"]["strict-transport-security"] == "max-age=1"
    assert res["headerRetryAfter"] is None


def test_no_untracked_threads_or_runtime_writes() -> None:
    for py in CC.glob("*.py"):
        src = py.read_text(encoding="utf-8")
        assert "asyncio.to_thread" not in src, py.name
        assert "asyncio.create_task" not in src, py.name
    assert (CC / "frontend" / "js" / "panel.js").is_file()
    assert "open(" not in (CC / "panel.py").read_text(encoding="utf-8")


def test_html_meta_parser_without_bs4() -> None:
    mod = _load_mod("html_meta")
    html = """<!doctype html><html><head>
    <title> Hello &amp; world </title>
    <meta name="description" content="Desc">
    <meta property="og:title" content="OG T"/>
    <meta property="og:title" content="second ignored">
    <meta property="og:image" content="https://x/y.png">
    <link rel="Canonical alternate" href="https://example.com/c">
    </head><body><title>not this</title></body></html>"""
    meta = mod.parse_html_meta(html)
    assert meta == {
        "title": "Hello & world",
        "description": "Desc",
        "ogTitle": "OG T",
        "ogDescription": "",
        "ogImage": "https://x/y.png",
        "canonical": "https://example.com/c",
    }
    assert mod.parse_html_meta("<title>unclosed")["title"] == "unclosed"
    assert mod.parse_html_meta("")["title"] == ""
    assert "bs4" not in (CC / "views.py").read_text(encoding="utf-8")
