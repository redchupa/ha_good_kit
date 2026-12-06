"""Extract page metadata with the stdlib HTML parser.

Replaces BeautifulSoup: depending on beautifulsoup4 could leave Home
Assistant's bundled bs4 half-upgraded ("No module named bs4._deprecation").
"""
from __future__ import annotations

from html.parser import HTMLParser


class _MetaParser(HTMLParser):
    """Collect <title>, the first matching <meta> tags and rel=canonical (stdlib only)."""

    _META_KEYS = {
        ("name", "description"): "description",
        ("property", "og:title"): "ogTitle",
        ("property", "og:description"): "ogDescription",
        ("property", "og:image"): "ogImage",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.result: dict[str, str] = {
            "title": "",
            "description": "",
            "ogTitle": "",
            "ogDescription": "",
            "ogImage": "",
            "canonical": "",
        }
        self._found: set[str] = set()
        self._in_title = False
        self._title_done = False
        self._title_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: (v or "") for k, v in attrs}
        if tag == "title" and not self._title_done:
            self._in_title = True
        elif tag == "meta":
            for (attr, val), key in self._META_KEYS.items():
                if key not in self._found and a.get(attr) == val:
                    self._found.add(key)
                    self.result[key] = a.get("content", "")
        elif tag == "link" and "canonical" not in self._found:
            if "canonical" in a.get("rel", "").lower().split():
                self._found.add("canonical")
                self.result["canonical"] = a.get("href", "")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag == "title" and self._in_title:
            self._in_title = False
            self._title_done = True
            self.result["title"] = "".join(self._title_parts).strip()

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title_parts.append(data)


def parse_html_meta(raw_html: str) -> dict[str, str]:
    """Extract title/description/OpenGraph/canonical from an HTML document."""
    parser = _MetaParser()
    try:
        parser.feed(raw_html)
        parser.close()
    except Exception:  # noqa: BLE001 - malformed HTML must never break the view
        pass
    if parser._in_title and not parser.result["title"]:
        parser.result["title"] = "".join(parser._title_parts).strip()
    return parser.result
