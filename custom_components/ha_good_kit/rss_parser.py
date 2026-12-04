"""Pure-Python RSS 2.0 / Atom XML feed parser (stdlib only)."""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree as ET

_TAG_RE = re.compile(r"<[^>]+>")
# A plain DOCTYPE line (no internal subset) appears in some old RSS 0.91 feeds
# and is dropped; anything declaring entities is refused before parsing.
_SIMPLE_DOCTYPE_RE = re.compile(r"<!DOCTYPE[^\[>]*>", re.IGNORECASE)
_DTD_RE = re.compile(r"<!(DOCTYPE|ENTITY)", re.IGNORECASE)


def public_link(value: str | None, base: str) -> str:
    if not value:
        return ""
    try:
        resolved = urljoin(base, value.strip())
        parsed = urlsplit(resolved)
        return resolved if parsed.scheme in ("http", "https") else ""
    except ValueError:
        return ""


def _strip_html(raw: str | None) -> str:
    if not raw:
        return ""
    return " ".join(_TAG_RE.sub(" ", raw).split())


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _child_text(el: ET.Element, *names: str) -> str:
    wanted = {n.lower() for n in names}
    for child in el:
        if _local(child.tag) in wanted:
            txt = "".join(child.itertext()).strip()
            if txt:
                return txt
    return ""


def _atom_link(el: ET.Element) -> str:
    fallback = ""
    for child in el:
        if _local(child.tag) == "link":
            href = (child.attrib.get("href") or "").strip()
            rel = (child.attrib.get("rel") or "alternate").lower()
            if href:
                if rel == "alternate":
                    return href
                if not fallback:
                    fallback = href
            txt = "".join(child.itertext()).strip()
            if txt and not fallback:
                fallback = txt
    return fallback


def parse_feed_xml(xml_text: str, final_url: str) -> dict[str, Any]:
    """Parse RSS 2.0 / Atom XML into the Good Tools frontend schema."""
    cleaned = _SIMPLE_DOCTYPE_RE.sub("", xml_text, count=1)
    if _DTD_RE.search(cleaned):
        raise ValueError("DTD·엔티티 선언이 들어 있는 피드는 열 수 없습니다.")
    try:
        root = ET.fromstring(cleaned.strip())
    except ET.ParseError as exc:
        raise ValueError("RSS/Atom XML 형식을 해석할 수 없습니다.") from exc

    parsed_final = urlsplit(final_url)
    root_name = _local(root.tag)
    items: list[dict[str, Any]] = []

    if root_name == "feed":  # Atom
        title = _child_text(root, "title") or parsed_final.hostname or ""
        description = _child_text(root, "subtitle", "tagline")
        link = public_link(_atom_link(root), final_url) or final_url
        for entry in root:
            if _local(entry.tag) != "entry":
                continue
            author = ""
            for ch in entry:
                if _local(ch.tag) == "author":
                    author = _child_text(ch, "name") or "".join(ch.itertext()).strip()
                    break
            cats = [
                (ch.attrib.get("label") or ch.attrib.get("term") or "").strip()
                for ch in entry
                if _local(ch.tag) == "category"
            ]
            snippet = _strip_html(_child_text(entry, "summary", "content"))[:400]
            items.append(
                {
                    "title": _child_text(entry, "title") or "(제목 없음)",
                    "link": public_link(_atom_link(entry), final_url),
                    "pubDate": _child_text(entry, "published", "updated"),
                    "author": author,
                    "snippet": snippet,
                    "categories": [c for c in cats if c][:5],
                }
            )
            if len(items) >= 50:
                break
        return {"title": title, "description": description, "link": link, "items": items}

    # RSS 2.0 / RDF
    channel = next((ch for ch in root if _local(ch.tag) == "channel"), root)
    title = _child_text(channel, "title") or parsed_final.hostname or ""
    description = _child_text(channel, "description")
    link = public_link(_child_text(channel, "link"), final_url) or final_url

    raw_items = [ch for ch in channel if _local(ch.tag) == "item"]
    if not raw_items:
        raw_items = [ch for ch in root if _local(ch.tag) == "item"]

    for entry in raw_items[:50]:
        cats = [
            "".join(ch.itertext()).strip()
            for ch in entry
            if _local(ch.tag) == "category" and "".join(ch.itertext()).strip()
        ]
        snippet = _strip_html(_child_text(entry, "description", "encoded", "summary"))[:400]
        items.append(
            {
                "title": _child_text(entry, "title") or "(제목 없음)",
                "link": public_link(_child_text(entry, "link") or _atom_link(entry), final_url),
                "pubDate": _child_text(entry, "pubdate", "date", "updated"),
                "author": _child_text(entry, "creator", "author"),
                "snippet": snippet,
                "categories": cats[:5],
            }
        )

    return {"title": title, "description": description, "link": link, "items": items}
