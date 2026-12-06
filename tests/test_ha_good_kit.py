"""Unit, SSRF, concurrency, Hassfest, and security tests for Good Tools Kit."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import py_compile
import sys
import types

from PIL import Image
import pytest

ROOT = Path(__file__).resolve().parent.parent
CC = ROOT / "custom_components" / "ha_good_kit"


def _load_mod(name: str):
    pkg = "ha_good_kit_testpkg"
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


def test_manifest_hassfest_order_and_requirements() -> None:
    manifest = json.loads((CC / "manifest.json").read_text(encoding="utf-8"))
    keys = list(manifest.keys())
    assert keys[0] == "domain"
    assert keys[1] == "name"
    assert keys[2:] == sorted(keys[2:])
    assert manifest["domain"] == "ha_good_kit"
    assert manifest["config_flow"] is True
    reqs = [r.lower() for r in manifest.get("requirements", [])]
    assert not any(r.startswith(("requests", "aiohttp")) for r in reqs)
    # bs4 was dropped: HA ships its own copy and our pin could leave it
    # half-upgraded ("No module named bs4._deprecation").
    assert not any(r.startswith("beautifulsoup4") for r in reqs)
    assert any(r.startswith("dnspython") for r in reqs)


def test_translations_10_languages_parity() -> None:
    def flat_keys(obj, prefix=""):
        out = set()
        for k, v in obj.items():
            p = f"{prefix}.{k}" if prefix else k
            if isinstance(v, dict):
                out |= flat_keys(v, p)
            else:
                out.add(p)
        return out

    strings = json.loads((CC / "strings.json").read_text(encoding="utf-8"))
    en = json.loads((CC / "translations" / "en.json").read_text(encoding="utf-8"))
    assert strings == en
    expected = {"de", "en", "es", "fr", "it", "ja", "ko", "nl", "pt", "zh-Hans"}
    actual = {p.stem for p in (CC / "translations").glob("*.json")}
    assert actual == expected
    base = flat_keys(strings)
    for lang in expected:
        data = json.loads((CC / "translations" / f"{lang}.json").read_text(encoding="utf-8"))
        assert flat_keys(data) == base


def test_all_python_modules_compile_and_no_private_ips() -> None:
    for py in CC.glob("*.py"):
        py_compile.compile(str(py), doraise=True)

    forbidden = ("192" + ".168.1.129", "192" + ".168.1.118", "ha.red" + "chupa.com")
    for p in ROOT.rglob("*"):
        if p.resolve() == Path(__file__).resolve():
            continue
        if p.is_file() and p.suffix in {".py", ".json", ".md", ".js", ".html", ".yml"}:
            if ".git" in p.parts:
                continue
            txt = p.read_text(encoding="utf-8", errors="ignore")
            for bad in forbidden:
                assert bad not in txt, f"Forbidden token {bad!r} found in {p}"


def test_brand_assets_rgba() -> None:
    icon = Image.open(CC / "brand" / "icon.png")
    icon2x = Image.open(CC / "brand" / "icon@2x.png")
    logo = Image.open(CC / "brand" / "logo.png")
    assert icon.mode == "RGBA" and icon.size == (256, 256)
    assert icon2x.mode == "RGBA" and icon2x.size == (512, 512)
    assert logo.mode == "RGBA" and logo.size[1] == 256


@pytest.mark.asyncio
async def test_ssrf_blocks_private_metadata_and_ipv6_mapped() -> None:
    _load_mod("const")
    ssrf = _load_mod("ssrf")

    for ip in (
        "127.0.0.1",
        "10.1.2.3",
        "172.16.0.1",
        "172.30.32.2",
        "169.254.169.254",
        "100.64.0.1",
        "::1",
        "::ffff:127.0.0.1",
        "fe80::1",
        "fc00::1",
        "2001:db8::1",
    ):
        assert ssrf.is_private_ip(ip) is True, f"Expected private: {ip}"

    assert ssrf.is_private_ip("1.1.1.1") is False
    assert ssrf.is_private_ip("8.8.8.8") is False

    for bad_url in (
        "http://localhost/admin",
        "http://169.254.169.254/latest/meta-data/",
        "file:///etc/passwd",
        "http://user:pass@example.com/",
        "http://service.internal/",
    ):
        with pytest.raises(ssrf.SSRFError):
            await ssrf.resolve_public_target(bad_url)


def test_lan_and_wol_safety() -> None:
    _load_mod("const")
    _load_mod("outbound")
    _load_mod("ssrf")
    lan = _load_mod("lan")

    pkt = lan.build_magic_packet("AA:BB:CC:DD:EE:FF")
    assert len(pkt) == 102 and pkt[:6] == b"\xff" * 6

    with pytest.raises(ValueError):
        lan.build_magic_packet("INVALID")

    assert lan.is_lan_address("10.0.1.5") is True
    assert lan.is_lan_address("172.30.32.1") is False  # Supervisor subnet blocked!
    assert lan.is_lan_address("172.30.33.5") is False
    assert lan.is_lan_address("8.8.8.8") is False


@pytest.mark.asyncio
async def test_outbound_policy_and_budget() -> None:
    outbound_mod = _load_mod("outbound")
    policy = outbound_mod.OutboundPolicy(gap=5.0, first_wait=0.0)

    with pytest.raises(outbound_mod.OutboundBusy):
        async def _hit_429(observe):
            observe(429, "90")
        await policy.run("example.com", _hit_429)

    budget = outbound_mod.RouteBudget(max_active=1, per_minute=5)
    budget.acquire()
    with pytest.raises(outbound_mod.OutboundBusy):
        budget.acquire()
    budget.release()


@pytest.mark.asyncio
async def test_storage_rev_conflict_and_corrupt_quarantine(tmp_path: Path) -> None:
    _load_mod("const")
    storage = _load_mod("storage")
    store = storage.GoodToolsStore(tmp_path)

    # Corrupt file quarantine
    (tmp_path / "clipboard.json").write_text("{not valid json", encoding="utf-8")
    clips = await store.get_clipboard()
    assert clips == []
    assert "clipboard" in store.recovered

    # Add & rev conflict check
    item, _ = await store.add_clipboard({"title": "Memo", "content": "Hello", "tag": "home"})
    assert item["rev"] == 0

    updated, _ = await store.patch_clipboard(item["id"], {"content": "Updated", "rev": 0})
    assert updated["rev"] == 1

    with pytest.raises(storage.StorageConflictError) as exc_info:
        await store.patch_clipboard(item["id"], {"content": "Stale write", "rev": 0})
    assert exc_info.value.status == 409

    # Prefs patch merge
    p1 = await store.patch_prefs({"favorites": {"add": ["json", "cron"]}, "theme": "ocean"})
    assert p1["favorites"] == ["json", "cron"] and p1["theme"] == "ocean" and p1["rev"] == 1


def test_rss_and_atom_parser() -> None:
    rss = _load_mod("rss_parser")
    atom_xml = """<?xml version="1.0" encoding="utf-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <title>Test Feed</title>
      <entry>
        <title>Entry 1</title>
        <link href="https://example.com/post-1" />
        <summary>&lt;p&gt;Hello &lt;b&gt;world&lt;/b&gt;&lt;/p&gt;</summary>
      </entry>
    </feed>"""
    parsed = rss.parse_feed_xml(atom_xml, "https://example.com/atom.xml")
    assert parsed["title"] == "Test Feed"
    assert len(parsed["items"]) == 1
    assert parsed["items"][0]["snippet"] == "Hello world"
    assert parsed["items"][0]["link"] == "https://example.com/post-1"
