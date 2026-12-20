"""Authenticated Home Assistant HTTP views for Good Tools Kit (pure async Python)."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
import re
from typing import Any
from urllib.parse import urlsplit

from aiohttp import web
import dns.asyncresolver
import dns.exception

from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant
from homeassistant.helpers.template import Template

from .const import API_PREFIX, APP_VERSION, DOMAIN
from .coordinator import GoodToolsCoordinator
from .html_meta import parse_html_meta
from .lan import check_tcp_port, check_tcp_ports, inspect_ssl, ping_host, send_wake_on_lan_sync
from .notify_targets import async_send_notify
from .outbound import OutboundBusy
from .rss_parser import parse_feed_xml
from .ssrf import SSRFError, fetch_public
from .storage import StorageConflictError

# hass.data flag (outside hass.data[DOMAIN], whose keys are entry ids): views
# can only be registered once per Home Assistant run.
_VIEWS_KEY = f"{DOMAIN}_views_registered"

MAX_JSON_BODY = 128 * 1024
DOMAIN_RE = re.compile(r"^[a-z0-9.-]+\.[a-z]{2,}$", re.IGNORECASE)


def _get_coord(hass: HomeAssistant) -> GoodToolsCoordinator | None:
    for val in hass.data.get(DOMAIN, {}).values():
        if isinstance(val, dict) and "coordinator" in val:
            return val["coordinator"]
    return None


def _is_admin(request: web.Request) -> bool:
    user = request.get("hass_user")
    return bool(user and user.is_admin)


def _json_resp(payload: Any, status: int = 200, extra_headers: dict[str, str] | None = None) -> web.Response:
    headers = {
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        **(extra_headers or {}),
    }
    return web.json_response(payload, status=status, headers=headers)


async def _read_json(request: web.Request) -> dict[str, Any]:
    raw = await request.read()
    if len(raw) > MAX_JSON_BODY:
        raise StorageConflictError(413, "요청 크기가 제한을 초과했습니다.")
    if not raw:
        return {}
    try:
        data = json.loads(raw.decode("utf-8"))
        return data if isinstance(data, dict) else {}
    except (UnicodeDecodeError, ValueError) as exc:
        raise StorageConflictError(400, "올바른 JSON 형식이 아닙니다.") from exc


class GoodHealthView(HomeAssistantView):
    url = f"{API_PREFIX}/health"
    name = "api:ha_good_kit:health"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        coord = _get_coord(request.app["hass"])
        if not coord:
            return _json_resp({"error": "not_loaded"}, 503)
        return _json_resp(
            {
                "status": "ok",
                "version": APP_VERSION,
                "allowNetworkTools": coord.allow_network_tools,
                "allowUrlTools": coord.allow_network_tools and _is_admin(request),
                "allowLanTools": coord.allow_lan_tools and _is_admin(request),
                "defaultTheme": coord.default_theme,
                "recovered": sorted(coord.store.recovered),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )


class GoodUnshortenView(HomeAssistantView):
    url = f"{API_PREFIX}/unshorten"
    name = "api:ha_good_kit:unshorten"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        coord = _get_coord(request.app["hass"])
        if not coord:
            return _json_resp({"error": "not_loaded"}, 503)
        if not coord.allow_network_tools:
            return _json_resp({"error": "네트워크 도구가 설정에서 비활성화되어 있습니다."}, 403)
        if not _is_admin(request):
            # Fetching a URL the caller chooses turns Home Assistant into a fetcher: admins only.
            return _json_resp({"error": "이 도구는 관리자만 사용할 수 있습니다."}, 403)
        try:
            body = await _read_json(request)
            url = body.get("url")
            if not url or not isinstance(url, str):
                return _json_resp({"error": "변환할 URL을 입력해 주세요."}, 400)
            coord.public_budget.acquire()
            try:
                res = await fetch_public(url, coord.outbound, trace=True)
                return _json_resp(
                    {
                        "originalUrl": url.strip(),
                        "finalUrl": res["finalUrl"],
                        "hops": len(res["chain"]),
                        "chain": res["chain"],
                    }
                )
            finally:
                coord.public_budget.release()
        except OutboundBusy as exc:
            return _json_resp({"error": str(exc)}, 429, {"Retry-After": str(exc.seconds)})
        except (SSRFError, StorageConflictError, ValueError) as exc:
            return _json_resp({"error": str(exc)}, getattr(exc, "status", 400))


class GoodIpInfoView(HomeAssistantView):
    url = f"{API_PREFIX}/ipinfo"
    name = "api:ha_good_kit:ipinfo"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        coord = _get_coord(request.app["hass"])
        if not coord:
            return _json_resp({"error": "not_loaded"}, 503)
        if not coord.allow_network_tools:
            return _json_resp({"error": "네트워크 도구가 설정에서 비활성화되어 있습니다."}, 403)

        client_ip = (
            (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
            or request.headers.get("X-Real-IP")
            or request.remote
            or "unknown"
        )

        async def _load_ip() -> dict[str, Any]:
            try:
                res = await fetch_public("https://ipwho.is/", coord.outbound, max_hops=0, max_bytes=65536)
                if 200 <= res["status"] < 300:
                    d = json.loads(res["text"])
                    if d.get("success") is not False:
                        conn = d.get("connection") or {}
                        tz = d.get("timezone") or {}
                        return {
                            "ip": d.get("ip", ""),
                            "type": d.get("type", ""),
                            "country": d.get("country", ""),
                            "countryCode": d.get("country_code", ""),
                            "region": d.get("region", ""),
                            "city": d.get("city", ""),
                            "isp": conn.get("isp") or conn.get("org") or "",
                            "asn": f"AS{conn['asn']}" if conn.get("asn") else "",
                            "timezone": tz.get("id", ""),
                            "latitude": d.get("latitude"),
                            "longitude": d.get("longitude"),
                        }
            except OutboundBusy:
                raise
            except Exception:  # noqa: BLE001
                pass

            res2 = await fetch_public(
                "https://api.ipify.org?format=json", coord.outbound, max_hops=0, max_bytes=65536
            )
            if 200 <= res2["status"] < 300:
                d2 = json.loads(res2["text"])
                return {"ip": d2.get("ip", ""), "country": "", "city": "", "isp": "", "timezone": ""}
            raise ValueError("Public IP lookup failed")

        public_info = None
        try:
            coord.public_budget.acquire()
            try:
                public_info = await coord.ip_lookup.get(_load_ip)
            finally:
                coord.public_budget.release()
        except OutboundBusy as exc:
            return _json_resp({"error": str(exc)}, 429, {"Retry-After": str(exc.seconds)})
        except Exception:  # noqa: BLE001
            public_info = None

        return _json_resp(
            {
                "clientIp": client_ip,
                "userAgent": request.headers.get("User-Agent", ""),
                "publicInfo": public_info,
                "fetchedAt": datetime.now(timezone.utc).isoformat(),
            }
        )


class GoodExchangeRatesView(HomeAssistantView):
    url = f"{API_PREFIX}/exchange-rates"
    name = "api:ha_good_kit:exchange_rates"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        coord = _get_coord(request.app["hass"])
        if not coord:
            return _json_resp({"error": "not_loaded"}, 503)
        if not coord.allow_network_tools:
            return _json_resp({"error": "네트워크 도구가 설정에서 비활성화되어 있습니다."}, 403)

        async def _load_rates() -> dict[str, Any]:
            res = await fetch_public(
                "https://api.frankfurter.dev/v1/latest?base=KRW", coord.outbound, max_bytes=16384
            )
            if not (200 <= res["status"] < 300):
                raise ValueError("rate fetch failed")
            d = json.loads(res["text"])
            if d.get("base") != "KRW" or not isinstance(d.get("rates"), dict) or "USD" not in d["rates"]:
                raise ValueError("invalid rates")
            return {"date": d.get("date", ""), "rates": d["rates"], "source": "Frankfurter / ECB"}

        try:
            coord.public_budget.acquire()
            try:
                data = await coord.rate_lookup.get(_load_rates)
                return _json_resp(data)
            finally:
                coord.public_budget.release()
        except OutboundBusy as exc:
            return _json_resp({"error": str(exc)}, 429, {"Retry-After": str(exc.seconds)})
        except Exception:  # noqa: BLE001
            return _json_resp({"error": "환율 조회 실패 / Could not refresh rates."}, 502)


class GoodDnsView(HomeAssistantView):
    url = f"{API_PREFIX}/dns"
    name = "api:ha_good_kit:dns"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        coord = _get_coord(request.app["hass"])
        if not coord:
            return _json_resp({"error": "not_loaded"}, 503)
        if not coord.allow_network_tools:
            return _json_resp({"error": "네트워크 도구가 설정에서 비활성화되어 있습니다."}, 403)
        if not _is_admin(request):
            # Fetching a URL the caller chooses turns Home Assistant into a fetcher: admins only.
            return _json_resp({"error": "이 도구는 관리자만 사용할 수 있습니다."}, 403)

        try:
            body = await _read_json(request)
            domain = body.get("domain")
            if not domain or not isinstance(domain, str):
                return _json_resp({"error": "조회할 도메인을 입력해 주세요."}, 400)
            clean = re.sub(r"^https?://", "", domain.strip(), flags=re.IGNORECASE).split("/")[0].lower()
            if not DOMAIN_RE.fullmatch(clean):
                return _json_resp({"error": "올바른 도메인 형식이 아닙니다."}, 400)

            coord.public_budget.acquire()
            try:
                resolver = await coord.async_get_dns_resolver()

                async def _resolve_all(_observe):
                    records: dict[str, list[Any]] = {}
                    failed: list[str] = []
                    for rtype in ("A", "AAAA", "MX", "TXT", "CNAME", "NS"):
                        records[rtype] = []
                        try:
                            ans = await asyncio.wait_for(resolver.resolve(clean, rtype), timeout=4.0)
                            if rtype == "MX":
                                records[rtype] = [
                                    {"priority": int(r.preference), "exchange": str(r.exchange).rstrip(".")}
                                    for r in ans
                                ]
                            elif rtype == "TXT":
                                records[rtype] = [
                                    "".join(s.decode("utf-8", errors="replace") for s in r.strings)
                                    for r in ans
                                ]
                            else:
                                records[rtype] = [str(r).rstrip(".") for r in ans]
                        except (dns.resolver.NoAnswer, dns.resolver.NXDOMAIN, dns.resolver.NoNameservers):
                            continue
                        except (dns.exception.DNSException, TimeoutError):
                            failed.append(rtype)
                    return records, failed

                records, failed = await coord.outbound.run(clean, _resolve_all)
                return _json_resp({"domain": clean, "records": records, "failedTypes": failed})
            finally:
                coord.public_budget.release()
        except OutboundBusy as exc:
            return _json_resp({"error": str(exc)}, 429, {"Retry-After": str(exc.seconds)})
        except StorageConflictError as exc:
            return _json_resp({"error": str(exc)}, exc.status)


class GoodFetchHtmlView(HomeAssistantView):
    url = f"{API_PREFIX}/fetch-html"
    name = "api:ha_good_kit:fetch_html"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        coord = _get_coord(request.app["hass"])
        if not coord:
            return _json_resp({"error": "not_loaded"}, 503)
        if not coord.allow_network_tools:
            return _json_resp({"error": "네트워크 도구가 설정에서 비활성화되어 있습니다."}, 403)
        if not _is_admin(request):
            # Fetching a URL the caller chooses turns Home Assistant into a fetcher: admins only.
            return _json_resp({"error": "이 도구는 관리자만 사용할 수 있습니다."}, 403)
        try:
            body = await _read_json(request)
            url = body.get("url")
            if not url or not isinstance(url, str):
                return _json_resp({"error": "가져올 URL을 입력해 주세요."}, 400)
            coord.public_budget.acquire()
            try:
                res = await fetch_public(
                    url,
                    coord.outbound,
                    headers={"Accept": "text/html,application/xhtml+xml,text/plain,*/*"},
                )
                html = res["text"]

                meta = await request.app["hass"].async_add_executor_job(parse_html_meta, html)
                headers = {
                    k: res["headers"][k]
                    for k in ("content-type", "server", "cache-control", "content-length", "x-powered-by")
                    if k in res["headers"]
                }
                return _json_resp(
                    {
                        "url": res["finalUrl"],
                        "status": res["status"],
                        "headers": headers,
                        "meta": meta,
                        "size": len(html.encode("utf-8")),
                        "html": html,
                    }
                )
            finally:
                coord.public_budget.release()
        except OutboundBusy as exc:
            return _json_resp({"error": str(exc)}, 429, {"Retry-After": str(exc.seconds)})
        except (SSRFError, StorageConflictError, ValueError) as exc:
            return _json_resp({"error": str(exc)}, getattr(exc, "status", 400))


class GoodRssView(HomeAssistantView):
    url = f"{API_PREFIX}/rss"
    name = "api:ha_good_kit:rss"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        coord = _get_coord(request.app["hass"])
        if not coord:
            return _json_resp({"error": "not_loaded"}, 503)
        if not coord.allow_network_tools:
            return _json_resp({"error": "네트워크 도구가 설정에서 비활성화되어 있습니다."}, 403)
        if not _is_admin(request):
            # Fetching a URL the caller chooses turns Home Assistant into a fetcher: admins only.
            return _json_resp({"error": "이 도구는 관리자만 사용할 수 있습니다."}, 403)
        try:
            body = await _read_json(request)
            url = body.get("url")
            if not url or not isinstance(url, str):
                return _json_resp({"error": "RSS/Atom 피드 URL을 입력해 주세요."}, 400)

            async def _load() -> dict[str, Any]:
                res = await fetch_public(
                    url,
                    coord.outbound,
                    headers={
                        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"
                    },
                )
                if not (200 <= res["status"] < 300):
                    raise ValueError(f"피드 서버 응답 오류 (HTTP {res['status']})")
                return await request.app["hass"].async_add_executor_job(
                    parse_feed_xml, res["text"], res["finalUrl"]
                )

            coord.public_budget.acquire()
            try:
                cached = coord.feed_lookups.get(url.strip())
                data = await (cached.get(_load) if cached else _load())
                return _json_resp(data)
            finally:
                coord.public_budget.release()
        except OutboundBusy as exc:
            return _json_resp({"error": str(exc)}, 429, {"Retry-After": str(exc.seconds)})
        except (SSRFError, StorageConflictError, ValueError) as exc:
            return _json_resp({"error": str(exc)}, getattr(exc, "status", 400))


class GoodFeedsView(HomeAssistantView):
    url = f"{API_PREFIX}/feeds"
    name = "api:ha_good_kit:feeds"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        coord = _get_coord(request.app["hass"])
        if not coord:
            return _json_resp({"error": "not_loaded"}, 503)
        return _json_resp({"feeds": await coord.store.get_feeds()})

    async def post(self, request: web.Request) -> web.Response:
        coord = _get_coord(request.app["hass"])
        if not coord:
            return _json_resp({"error": "not_loaded"}, 503)
        try:
            body = await _read_json(request)
            name, url = body.get("name"), body.get("url")
            if not name or not url or not isinstance(name, str) or not isinstance(url, str):
                return _json_resp({"error": "피드 이름과 URL을 모두 입력해 주세요."}, 400)
            parsed = urlsplit(url.strip())
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                return _json_resp({"error": "http:// 또는 https:// URL만 저장할 수 있습니다."}, 400)
            feed, feeds = await coord.store.add_feed(name, url.strip())
            request.app["hass"].async_create_task(coord.async_request_refresh())
            return _json_resp({"feed": feed, "feeds": feeds}, 201)
        except StorageConflictError as exc:
            return _json_resp({"error": str(exc), **exc.extra}, exc.status)


class GoodFeedItemView(HomeAssistantView):
    url = f"{API_PREFIX}/feeds/{{feed_id}}"
    name = "api:ha_good_kit:feed_item"
    requires_auth = True

    async def delete(self, request: web.Request, feed_id: str) -> web.Response:
        coord = _get_coord(request.app["hass"])
        if not coord:
            return _json_resp({"error": "not_loaded"}, 503)
        feeds = await coord.store.delete_feed(feed_id)
        request.app["hass"].async_create_task(coord.async_request_refresh())
        return _json_resp({"feeds": feeds})


class GoodPrefsView(HomeAssistantView):
    url = f"{API_PREFIX}/prefs"
    name = "api:ha_good_kit:prefs"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        coord = _get_coord(request.app["hass"])
        if not coord:
            return _json_resp({"error": "not_loaded"}, 503)
        return _json_resp(await coord.store.get_prefs())

    async def put(self, request: web.Request) -> web.Response:
        coord = _get_coord(request.app["hass"])
        if not coord:
            return _json_resp({"error": "not_loaded"}, 503)
        try:
            body = await _read_json(request)
            return _json_resp(await coord.store.put_prefs(body))
        except StorageConflictError as exc:
            return _json_resp({"error": str(exc)}, exc.status)

    async def patch(self, request: web.Request) -> web.Response:
        coord = _get_coord(request.app["hass"])
        if not coord:
            return _json_resp({"error": "not_loaded"}, 503)
        try:
            body = await _read_json(request)
            return _json_resp(await coord.store.patch_prefs(body))
        except StorageConflictError as exc:
            return _json_resp({"error": str(exc)}, exc.status)


class GoodClipboardView(HomeAssistantView):
    url = f"{API_PREFIX}/clipboard"
    name = "api:ha_good_kit:clipboard"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        coord = _get_coord(request.app["hass"])
        if not coord:
            return _json_resp({"error": "not_loaded"}, 503)
        return _json_resp({"items": await coord.store.get_clipboard()})

    async def post(self, request: web.Request) -> web.Response:
        coord = _get_coord(request.app["hass"])
        if not coord:
            return _json_resp({"error": "not_loaded"}, 503)
        try:
            body = await _read_json(request)
            item, items = await coord.store.add_clipboard(body)
            request.app["hass"].async_create_task(coord.async_request_refresh())
            return _json_resp({"item": item, "items": items}, 201)
        except StorageConflictError as exc:
            return _json_resp({"error": str(exc), **exc.extra}, exc.status)


class GoodClipboardItemView(HomeAssistantView):
    url = f"{API_PREFIX}/clipboard/{{clip_id}}"
    name = "api:ha_good_kit:clipboard_item"
    requires_auth = True

    async def patch(self, request: web.Request, clip_id: str) -> web.Response:
        coord = _get_coord(request.app["hass"])
        if not coord:
            return _json_resp({"error": "not_loaded"}, 503)
        try:
            body = await _read_json(request)
            item, items = await coord.store.patch_clipboard(clip_id, body)
            request.app["hass"].async_create_task(coord.async_request_refresh())
            return _json_resp({"item": item, "items": items})
        except StorageConflictError as exc:
            return _json_resp({"error": str(exc), **exc.extra}, exc.status)

    async def delete(self, request: web.Request, clip_id: str) -> web.Response:
        coord = _get_coord(request.app["hass"])
        if not coord:
            return _json_resp({"error": "not_loaded"}, 503)
        items = await coord.store.delete_clipboard(clip_id)
        request.app["hass"].async_create_task(coord.async_request_refresh())
        return _json_resp({"items": items})


class GoodWolView(HomeAssistantView):
    url = f"{API_PREFIX}/wol"
    name = "api:ha_good_kit:wol"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        coord = _get_coord(request.app["hass"])
        if not coord:
            return _json_resp({"error": "not_loaded"}, 503)
        if not coord.allow_lan_tools or not _is_admin(request):
            return _json_resp({"error": "LAN 도구(WoL/포트 점검)가 비활성화되었거나 관리자 권한이 필요합니다."}, 403)
        try:
            body = await _read_json(request)
            coord.lan_budget.acquire()
            try:
                res = await request.app["hass"].async_add_executor_job(
                    send_wake_on_lan_sync,
                    body.get("mac", ""),
                    body.get("broadcastIp", "255.255.255.255"),
                    int(body.get("port", 9)),
                )
                return _json_resp({"ok": True, **res})
            finally:
                coord.lan_budget.release()
        except OutboundBusy as exc:
            return _json_resp({"error": str(exc)}, 429, {"Retry-After": str(exc.seconds)})
        except (StorageConflictError, ValueError, OSError) as exc:
            return _json_resp({"error": str(exc)}, getattr(exc, "status", 400))


class GoodPortCheckView(HomeAssistantView):
    url = f"{API_PREFIX}/port-check"
    name = "api:ha_good_kit:port_check"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        coord = _get_coord(request.app["hass"])
        if not coord:
            return _json_resp({"error": "not_loaded"}, 503)
        if not coord.allow_lan_tools or not _is_admin(request):
            return _json_resp({"error": "LAN 도구(WoL/포트 점검)가 비활성화되었거나 관리자 권한이 필요합니다."}, 403)
        try:
            body = await _read_json(request)
            coord.lan_budget.acquire()
            try:
                timeout_ms = min(5000, max(500, int(body.get("timeoutMs", 2500))))
                # "ports" (list or "22, 80, 8000-8010") checks many ports; "port" keeps the old reply.
                if "ports" in body:
                    res = await check_tcp_ports(body.get("host", ""), body.get("ports"), timeout_ms)
                else:
                    res = await check_tcp_port(body.get("host", ""), int(body.get("port", 0)), timeout_ms)
                return _json_resp(res)
            finally:
                coord.lan_budget.release()
        except OutboundBusy as exc:
            return _json_resp({"error": str(exc)}, 429, {"Retry-After": str(exc.seconds)})
        except (StorageConflictError, ValueError, OSError) as exc:
            return _json_resp({"error": str(exc)}, getattr(exc, "status", 400))


class GoodPingView(HomeAssistantView):
    url = f"{API_PREFIX}/ping"
    name = "api:ha_good_kit:ping"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        coord = _get_coord(request.app["hass"])
        if not coord:
            return _json_resp({"error": "not_loaded"}, 503)
        if not coord.allow_lan_tools or not _is_admin(request):
            return _json_resp({"error": "LAN 도구(WoL/포트 점검)가 비활성화되었거나 관리자 권한이 필요합니다."}, 403)
        try:
            body = await _read_json(request)
            coord.lan_budget.acquire()
            try:
                return _json_resp(await ping_host(body.get("host", ""), body.get("count", 4)))
            finally:
                coord.lan_budget.release()
        except OutboundBusy as exc:
            return _json_resp({"error": str(exc)}, 429, {"Retry-After": str(exc.seconds)})
        except (StorageConflictError, ValueError, OSError) as exc:
            return _json_resp({"error": str(exc)}, getattr(exc, "status", 400))


class GoodSslCheckView(HomeAssistantView):
    url = f"{API_PREFIX}/ssl-check"
    name = "api:ha_good_kit:ssl_check"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        coord = _get_coord(request.app["hass"])
        if not coord:
            return _json_resp({"error": "not_loaded"}, 503)
        if not coord.allow_network_tools:
            return _json_resp({"error": "네트워크 도구가 설정에서 비활성화되어 있습니다."}, 403)
        if not _is_admin(request):
            # Fetching a URL the caller chooses turns Home Assistant into a fetcher: admins only.
            return _json_resp({"error": "이 도구는 관리자만 사용할 수 있습니다."}, 403)
        try:
            body = await _read_json(request)
            coord.public_budget.acquire()
            try:
                res = await inspect_ssl(
                    body.get("host", ""),
                    int(body.get("port", 443)),
                    coord.outbound,
                    request.app["hass"].async_add_executor_job,
                )
                return _json_resp(res)
            finally:
                coord.public_budget.release()
        except OutboundBusy as exc:
            return _json_resp({"error": str(exc)}, 429, {"Retry-After": str(exc.seconds)})
        except (SSRFError, StorageConflictError, ValueError, OSError) as exc:
            return _json_resp({"error": str(exc)}, getattr(exc, "status", 400))


# --- Native Home Assistant Integration Endpoints (replaces Supervisor token bridge) ---

class GoodHaCapabilitiesView(HomeAssistantView):
    url = f"{API_PREFIX}/ha/capabilities"
    name = "api:ha_good_kit:ha_capabilities"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        coord = _get_coord(request.app["hass"])
        if not coord:
            return _json_resp({"error": "not_loaded"}, 503)
        return _json_resp(
            {
                "templates": coord.allow_template_eval and _is_admin(request),
                "notify": bool(coord.notify_service),
            }
        )


class GoodHaEntitiesView(HomeAssistantView):
    url = f"{API_PREFIX}/ha/entities"
    name = "api:ha_good_kit:ha_entities"
    requires_auth = True

    async def get(self, request: web.Request) -> web.Response:
        hass: HomeAssistant = request.app["hass"]
        coord = _get_coord(hass)
        if not coord:
            return _json_resp({"error": "not_loaded"}, 503)
        q = (request.query.get("q") or "").strip().lower()
        if not (2 <= len(q) <= 80):
            return _json_resp({"error": "2–80 characters"}, 400)
        try:
            coord.ha_budget.acquire()
            try:
                ids: list[str] = []
                for state in hass.states.async_all():
                    if q in state.entity_id.lower() or q in state.name.lower():
                        ids.append(state.entity_id)
                        if len(ids) >= 25:
                            break
                return _json_resp({"ids": ids})
            finally:
                coord.ha_budget.release()
        except OutboundBusy as exc:
            return _json_resp({"error": str(exc)}, 429, {"Retry-After": str(exc.seconds)})


class GoodHaTemplateView(HomeAssistantView):
    url = f"{API_PREFIX}/ha/template"
    name = "api:ha_good_kit:ha_template"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        hass: HomeAssistant = request.app["hass"]
        coord = _get_coord(hass)
        if not coord:
            return _json_resp({"error": "not_loaded"}, 503)
        if not coord.allow_template_eval or not _is_admin(request):
            return _json_resp({"error": "템플릿 평가는 설정에서 허용된 관리자만 사용할 수 있습니다."}, 403)
        try:
            body = await _read_json(request)
            text = body.get("template")
            if not isinstance(text, str) or not text.strip() or len(text) > 2048:
                return _json_resp({"error": "유효한 템플릿을 입력해 주세요."}, 400)
            coord.ha_budget.acquire()
            try:
                tpl = Template(text, hass)
                rendered = str(tpl.async_render(parse_result=False))
                if len(rendered) > 65536:
                    rendered = rendered[:65536]
                return _json_resp({"result": rendered})
            finally:
                coord.ha_budget.release()
        except OutboundBusy as exc:
            return _json_resp({"error": str(exc)}, 429, {"Retry-After": str(exc.seconds)})
        except Exception as exc:  # noqa: BLE001
            return _json_resp({"error": f"템플릿 오류: {type(exc).__name__}"}, 400)


class GoodHaNotifyView(HomeAssistantView):
    url = f"{API_PREFIX}/ha/notify"
    name = "api:ha_good_kit:ha_notify"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        hass: HomeAssistant = request.app["hass"]
        coord = _get_coord(hass)
        if not coord:
            return _json_resp({"error": "not_loaded"}, 503)
        if not coord.notify_service:
            return _json_resp({"error": "알림 대상 모바일 서비스가 설정되지 않았습니다."}, 403)
        try:
            body = await _read_json(request)
            message = body.get("message")
            if not isinstance(message, str) or not message.strip() or len(message) > 2000:
                return _json_resp({"error": "유효한 알림 메시지를 입력해 주세요."}, 400)
            coord.ha_budget.acquire()
            try:
                await async_send_notify(
                    hass, coord.notify_service, message, "Good Tools Kit"
                )
                return web.Response(status=204)
            finally:
                coord.ha_budget.release()
        except OutboundBusy as exc:
            return _json_resp({"error": str(exc)}, 429, {"Retry-After": str(exc.seconds)})
        except Exception:  # noqa: BLE001
            return _json_resp({"error": "알림 전송에 실패했습니다."}, 502)


def async_register_views(hass: HomeAssistant) -> None:
    if hass.data.get(_VIEWS_KEY):
        return
    for view_cls in (
        GoodHealthView,
        GoodUnshortenView,
        GoodIpInfoView,
        GoodExchangeRatesView,
        GoodDnsView,
        GoodFetchHtmlView,
        GoodRssView,
        GoodFeedsView,
        GoodFeedItemView,
        GoodPrefsView,
        GoodClipboardView,
        GoodClipboardItemView,
        GoodWolView,
        GoodPortCheckView,
        GoodPingView,
        GoodSslCheckView,
        GoodHaCapabilitiesView,
        GoodHaEntitiesView,
        GoodHaTemplateView,
        GoodHaNotifyView,
    ):
        hass.http.register_view(view_cls())
    hass.data[_VIEWS_KEY] = True
