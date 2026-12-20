"""URL tools that fetch an address the caller picks are for administrators only (HACS review)."""
from __future__ import annotations

import ast
from pathlib import Path

VIEWS = Path(__file__).resolve().parent.parent / "custom_components" / "ha_good_kit" / "views.py"
URL_VIEWS = {"GoodUnshortenView", "GoodDnsView", "GoodFetchHtmlView", "GoodRssView", "GoodSslCheckView"}


def _classes() -> dict[str, ast.ClassDef]:
    tree = ast.parse(VIEWS.read_text(encoding="utf-8"))
    return {n.name: n for n in tree.body if isinstance(n, ast.ClassDef)}


def _calls(node: ast.AST) -> list[str]:
    return [c.func.id for c in ast.walk(node) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)]


def test_every_url_view_requires_admin() -> None:
    classes = _classes()
    for name in URL_VIEWS:
        assert name in classes, name
        post = next(f for f in classes[name].body if isinstance(f, ast.AsyncFunctionDef) and f.name == "post")
        assert "_is_admin" in _calls(post), f"{name}.post must check _is_admin"


def test_admin_check_happens_before_any_fetch() -> None:
    src = VIEWS.read_text(encoding="utf-8")
    for name in URL_VIEWS:
        block = src[src.index(f"class {name}("):]
        block = block[: block.index("\nclass ", 1)]
        assert block.index("_is_admin(request)") < block.index("_read_json(request)"), name


def test_health_reports_url_tools_only_for_admins() -> None:
    src = VIEWS.read_text(encoding="utf-8")
    assert '"allowUrlTools": coord.allow_network_tools and _is_admin(request)' in src
