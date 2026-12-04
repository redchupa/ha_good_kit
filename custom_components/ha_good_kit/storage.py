"""Per-file serialized JSON storage with atomic writes, rev conflict control, and quarantine."""
from __future__ import annotations

import asyncio
from collections.abc import Callable
import copy
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import uuid
from typing import Any

from .const import DEFAULT_THEMES
from .outbound import RunBlocking, run_blocking

_LOGGER = logging.getLogger(__name__)

DEFAULT_FEEDS = [
    {"id": "ha-blog", "name": "Home Assistant Blog", "url": "https://www.home-assistant.io/atom.xml"},
    {"id": "geeknews", "name": "GeekNews (한국어)", "url": "https://news.hada.io/rss/news"},
    {"id": "hn-front", "name": "Hacker News", "url": "https://hnrss.org/frontpage"},
]
VALID_THEMES = set(DEFAULT_THEMES)
VALID_LANGS = {"ko", "en", "ja", "zh", "zh-TW", "es", "de", "fr", "pt", "vi"}
MAX_PINNED = 20
MAX_UNPINNED = 50


class StorageConflictError(ValueError):
    """Error carrying HTTP status and payload for clipboard/feed/prefs mutations."""

    def __init__(self, status: int, message: str, extra: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.extra = extra or {}


def _tool_ids(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    seen: list[str] = []
    for item in value:
        if isinstance(item, str) and len(item) <= 64 and item not in seen:
            seen.append(item)
            if len(seen) >= 100:
                break
    return seen


def normalize_prefs(prefs: Any, default_theme: str = "system") -> dict[str, Any]:
    if not isinstance(prefs, dict):
        prefs = {}
    rev = prefs.get("rev")
    return {
        "favorites": _tool_ids(prefs.get("favorites")),
        "hiddenTools": _tool_ids(prefs.get("hiddenTools")),
        "lang": prefs.get("lang") if prefs.get("lang") in VALID_LANGS else "ko",
        "theme": prefs.get("theme") if prefs.get("theme") in VALID_THEMES else default_theme,
        "rev": rev if type(rev) is int and rev >= 0 else 0,
    }


def apply_list_change(items: list[str], change: Any, prepend: bool) -> list[str]:
    if not isinstance(change, dict):
        return items
    add = _tool_ids(change.get("add"))
    remove = set(_tool_ids(change.get("remove")))
    kept = [x for x in items if x not in remove and x not in add]
    return _tool_ids(add + kept if prepend else kept + add)


def normalize_clips(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    items = [
        {
            **it,
            "pinned": bool(it.get("pinned")),
            "rev": it["rev"] if type(it.get("rev")) is int else 0,
        }
        for it in raw
        if isinstance(it, dict) and isinstance(it.get("id"), str) and isinstance(it.get("content"), str)
    ]
    pinned = [it for it in items if it["pinned"]]
    unpinned = [it for it in items if not it["pinned"]][:MAX_UNPINNED]
    return pinned + unpinned


def clip_text(body: dict[str, Any], current: dict[str, Any] | None = None) -> dict[str, str]:
    cur = current or {}

    def pick(key: str, limit: int) -> str:
        val = body.get(key)
        return val.strip()[:limit] if isinstance(val, str) else str(cur.get(key, ""))

    content = body["content"].strip() if isinstance(body.get("content"), str) else str(cur.get("content", ""))
    if not content:
        raise StorageConflictError(400, "저장할 내용을 입력해 주세요.")
    if len(content) > 20000:
        raise StorageConflictError(400, "한 항목당 최대 20,000자까지 저장할 수 있습니다.")
    return {"title": pick("title", 100), "content": content, "tag": pick("tag", 30)}


class GoodToolsStore:
    """Serialized atomic JSON store for feeds.json, prefs.json, and clipboard.json."""

    def __init__(
        self,
        data_dir: Path,
        default_theme: str = "system",
        run_blocking: RunBlocking = run_blocking,
    ) -> None:
        # hass.config.path() is already absolute; no Path.resolve() disk access here.
        self.data_dir = data_dir
        self._run_blocking = run_blocking
        self.default_theme = default_theme
        self.feeds_file = self.data_dir / "feeds.json"
        self.clipboard_file = self.data_dir / "clipboard.json"
        self.prefs_file = self.data_dir / "prefs.json"
        self.recovered: set[str] = set()
        self._locks: dict[Path, asyncio.Lock] = {
            self.feeds_file: asyncio.Lock(),
            self.clipboard_file: asyncio.Lock(),
            self.prefs_file: asyncio.Lock(),
        }
        self._shapes = {
            self.feeds_file: list,
            self.clipboard_file: list,
            self.prefs_file: dict,
        }

    def _quarantine_sync(self, path: Path, reason: str) -> None:
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S")
        target = path.with_name(f"{path.name}.corrupt-{stamp}.json")
        try:
            os.replace(path, target)
            self.recovered.add(path.stem)
            _LOGGER.error("Good Tools %s corrupted (%s); moved to %s", path.name, reason, target.name)
        except FileNotFoundError:
            pass

    def _read_sync(self, path: Path, fallback: Any) -> Any:
        if not path.is_file():
            return copy.deepcopy(fallback)
        try:
            raw = path.read_text(encoding="utf-8")
            data = json.loads(raw)
        except (OSError, ValueError):
            self._quarantine_sync(path, "invalid JSON")
            return copy.deepcopy(fallback)
        expected = self._shapes.get(path)
        if expected and not isinstance(data, expected):
            self._quarantine_sync(path, "unexpected shape")
            return copy.deepcopy(fallback)
        return data

    def _write_sync(self, path: Path, data: Any) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f"{path.name}.{uuid.uuid4().hex[:8]}.tmp")
        try:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
        finally:
            if tmp.exists():
                tmp.unlink(missing_ok=True)

    async def read(self, path: Path, fallback: Any) -> Any:
        async with self._locks[path]:
            return await self._run_blocking(self._read_sync, path, fallback)

    async def mutate(self, path: Path, fallback: Any, updater: Callable[[Any], Any]) -> Any:
        async with self._locks[path]:
            current = await self._run_blocking(self._read_sync, path, fallback)
            updated = updater(current)
            await self._run_blocking(self._write_sync, path, updated)
            return updated

    async def get_feeds(self) -> list[dict[str, Any]]:
        return await self.read(self.feeds_file, DEFAULT_FEEDS)

    async def add_feed(self, name: str, url: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        new_feed = {"id": uuid.uuid4().hex[:8], "name": name.strip()[:80], "url": url}
        if not new_feed["name"] or len(new_feed["url"]) > 4096:
            raise StorageConflictError(400, "이름과 URL 길이를 확인해 주세요.")

        def _upd(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
            if len(items) >= 200:
                raise StorageConflictError(400, "피드는 최대 200개까지 저장할 수 있습니다.")
            return [*items, new_feed]

        feeds = await self.mutate(self.feeds_file, DEFAULT_FEEDS, _upd)
        return new_feed, feeds

    async def delete_feed(self, feed_id: str) -> list[dict[str, Any]]:
        return await self.mutate(
            self.feeds_file, DEFAULT_FEEDS, lambda items: [f for f in items if f.get("id") != feed_id]
        )

    async def get_prefs(self) -> dict[str, Any]:
        return normalize_prefs(await self.read(self.prefs_file, {}), self.default_theme)

    async def put_prefs(self, body: dict[str, Any]) -> dict[str, Any]:
        def _upd(stored: dict[str, Any]) -> dict[str, Any]:
            cur = normalize_prefs(stored, self.default_theme)
            return {
                "favorites": _tool_ids(body["favorites"])
                if isinstance(body.get("favorites"), list)
                else cur["favorites"],
                "hiddenTools": _tool_ids(body["hiddenTools"])
                if isinstance(body.get("hiddenTools"), list)
                else cur["hiddenTools"],
                "lang": body["lang"] if body.get("lang") in VALID_LANGS else cur["lang"],
                "theme": body["theme"] if body.get("theme") in VALID_THEMES else cur["theme"],
                "rev": cur["rev"] + 1,
            }

        return await self.mutate(self.prefs_file, {}, _upd)

    async def patch_prefs(self, body: dict[str, Any]) -> dict[str, Any]:
        def _upd(stored: dict[str, Any]) -> dict[str, Any]:
            cur = normalize_prefs(stored, self.default_theme)
            return {
                "favorites": apply_list_change(cur["favorites"], body.get("favorites"), True),
                "hiddenTools": apply_list_change(cur["hiddenTools"], body.get("hiddenTools"), False),
                "lang": body["lang"] if body.get("lang") in VALID_LANGS else cur["lang"],
                "theme": body["theme"] if body.get("theme") in VALID_THEMES else cur["theme"],
                "rev": cur["rev"] + 1,
            }

        return await self.mutate(self.prefs_file, {}, _upd)

    async def get_clipboard(self) -> list[dict[str, Any]]:
        return normalize_clips(await self.read(self.clipboard_file, []))

    async def add_clipboard(self, body: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        if not isinstance(body.get("content"), str):
            raise StorageConflictError(400, "저장할 내용을 입력해 주세요.")
        now = datetime.now(timezone.utc).isoformat()
        new_item = {
            "id": uuid.uuid4().hex[:8],
            **clip_text(body),
            "pinned": False,
            "rev": 0,
            "createdAt": now,
            "updatedAt": now,
        }
        items = await self.mutate(
            self.clipboard_file, [], lambda cur: normalize_clips([new_item, *normalize_clips(cur)])
        )
        return new_item, items

    async def patch_clipboard(
        self, clip_id: str, body: dict[str, Any]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        editing = any(k in body for k in ("title", "content", "tag"))
        updated_holder: dict[str, Any] = {}

        def _upd(stored: list[dict[str, Any]]) -> list[dict[str, Any]]:
            items = normalize_clips(stored)
            idx = next((i for i, it in enumerate(items) if it["id"] == clip_id), -1)
            if idx < 0:
                raise StorageConflictError(
                    404,
                    "다른 기기에서 삭제된 메모입니다. / This note was deleted on another device.",
                    {"items": items},
                )
            cur = items[idx]
            if editing and body.get("rev") != cur["rev"]:
                raise StorageConflictError(
                    409,
                    "다른 기기에서 먼저 수정했습니다. / Changed on another device.",
                    {"item": cur, "items": items},
                )
            if isinstance(body.get("pinned"), bool):
                pinned = body["pinned"]
            else:
                pinned = cur["pinned"] if editing else not cur["pinned"]
            if pinned and not cur["pinned"] and sum(1 for it in items if it["pinned"]) >= MAX_PINNED:
                raise StorageConflictError(
                    400,
                    f"고정 메모는 최대 {MAX_PINNED}개입니다. / Up to {MAX_PINNED} pinned notes.",
                    {"items": items},
                )
            updated = {
                **cur,
                **(clip_text(body, cur) if editing else {}),
                "pinned": pinned,
                "rev": cur["rev"] + 1,
                "updatedAt": datetime.now(timezone.utc).isoformat(),
            }
            items[idx] = updated
            updated_holder["item"] = updated
            return normalize_clips(items)

        items = await self.mutate(self.clipboard_file, [], _upd)
        return updated_holder["item"], items

    async def delete_clipboard(self, clip_id: str) -> list[dict[str, Any]]:
        return await self.mutate(
            self.clipboard_file,
            [],
            lambda cur: [it for it in normalize_clips(cur) if it["id"] != clip_id],
        )

    def summary_counts_sync(self) -> dict[str, int]:
        clips = normalize_clips(self._read_sync(self.clipboard_file, []))
        feeds = self._read_sync(self.feeds_file, DEFAULT_FEEDS)
        return {
            "clipboard_total": len(clips),
            "clipboard_pinned": sum(1 for c in clips if c.get("pinned")),
            "feeds_total": len(feeds),
            "recovered_count": len(self.recovered),
        }
