"""const.APP_VERSION must match manifest.json so the panel cache-buster and
diagnostics report the version that is actually installed."""
from __future__ import annotations

import json
from pathlib import Path
import re

CC = Path(__file__).resolve().parent.parent / "custom_components" / "ha_good_kit"


def test_app_version_matches_manifest() -> None:
    manifest = json.loads((CC / "manifest.json").read_text(encoding="utf-8"))
    const = (CC / "const.py").read_text(encoding="utf-8")
    match = re.search(r'^APP_VERSION = "([^"]+)"', const, re.M)
    assert match, "APP_VERSION missing from const.py"
    assert match.group(1) == manifest["version"]


def test_panel_iframe_is_outside_service_worker_fallback() -> None:
    """HA's service worker only leaves /api, /static, /auth, /local alone."""
    panel_js = (CC / "frontend" / "js" / "panel.js").read_text(encoding="utf-8")
    match = re.search(r"iframe\.src = '([^'?]+)", panel_js)
    assert match and match.group(1) == "/api/ha_good_kit_panel/index.html"
    const = (CC / "const.py").read_text(encoding="utf-8")
    assert 'STATIC_PANEL_URL = "/api/ha_good_kit_panel"' in const


def test_panel_host_fills_viewport() -> None:
    """height:100% collapses inside ha-panel-custom (150px iframe)."""
    panel_js = (CC / "frontend" / "js" / "panel.js").read_text(encoding="utf-8")
    assert "calc(100' + unit" in panel_js
    assert "height:100%" not in panel_js
