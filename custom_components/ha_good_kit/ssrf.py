"""SSRF protection with DNS validation and IP-pinned public HTTP requests."""
from __future__ import annotations

import asyncio
import ipaddress
import socket
from typing import Any
from urllib.parse import urljoin, urlsplit

import aiohttp
from aiohttp.abc import AbstractResolver

from .const import FETCH_TIMEOUT_SECONDS, MAX_RESPONSE_BYTES, USER_AGENT


class SSRFError(ValueError):
    """Raised when a URL fails SSRF validation or safety limits."""


def is_private_ip(ip: str) -> bool:
    """Return True if IP is private, loopback, link-local, CGNAT, multicast, or reserved."""
    if not isinstance(ip, str) or not ip or "%" in ip:
        return True
    cleaned = ip.lower().strip()
    if cleaned.startswith("::ffff:"):
        return is_private_ip(cleaned[7:])
    try:
        addr = ipaddress.ip_address(cleaned)
    except ValueError:
        return True

    if isinstance(addr, ipaddress.IPv4Address):
        parts = addr.packed
        a, b, c = parts[0], parts[1], parts[2]
        if a == 0:
            return True
        if a == 10:
            return True
        if a == 100 and 64 <= b <= 127:
            return True  # CGNAT
        if a == 127:
            return True
        if a == 169 and b == 254:
            return True  # link-local / cloud metadata
        if a == 172 and 16 <= b <= 31:
            return True
        if a == 192 and b == 168:
            return True
        if a == 192 and ((b == 0 and c in (0, 2)) or (b == 88 and c == 99)):
            return True
        if a == 198 and (b in (18, 19) or (b == 51 and c == 100)):
            return True
        if a == 203 and b == 0 and c == 113:
            return True
        if a >= 224:
            return True
        return not addr.is_global

    # IPv6: only global unicast 2000::/3 excluding documentation/special prefixes
    if addr.ipv4_mapped:
        return is_private_ip(str(addr.ipv4_mapped))
    exploded = addr.exploded.split(":")
    prefix = exploded[0]
    subnet = int(exploded[1], 16)
    if not prefix or prefix[0] not in ("2", "3"):
        return True
    if prefix == "2001" and (subnet < 0x200 or exploded[1] == "0db8"):
        return True
    if prefix in ("2002", "3fff"):
        return True
    return not addr.is_global


async def resolve_public_target(raw_url: str) -> tuple[str, str, str]:
    """Validate URL is public http/https and return (clean_url, hostname, pinned_ip)."""
    try:
        parsed = urlsplit(raw_url)
    except ValueError as exc:
        raise SSRFError("올바른 URL 형식이 아닙니다.") from exc

    if parsed.scheme not in ("http", "https"):
        raise SSRFError("http:// 또는 https:// 프로토콜만 허용됩니다.")
    if parsed.username or parsed.password:
        raise SSRFError("사용자 정보가 포함된 URL은 차단됩니다.")

    host = (parsed.hostname or "").lower().strip("[]").rstrip(".")
    if not host or host == "localhost" or host.endswith(".local") or host.endswith(".internal"):
        raise SSRFError("로컬 또는 내부 네트워크 주소는 보안상 차단됩니다.")

    # Direct IP literal check
    try:
        ipaddress.ip_address(host)
        if is_private_ip(host):
            raise SSRFError("사설 IP 주소는 보안상 차단됩니다.")
        return raw_url, host, host
    except ValueError:
        pass

    loop = asyncio.get_running_loop()
    try:
        infos = await loop.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except OSError as exc:
        raise SSRFError(f"도메인 DNS 조회에 실패했습니다: {host}") from exc

    addresses: list[str] = []
    for info in infos:
        addr = info[4][0]
        if is_private_ip(addr):
            raise SSRFError("사설 또는 내부 IP로 해석되는 주소는 보안상 차단됩니다.")
        if addr not in addresses:
            addresses.append(addr)

    if not addresses:
        raise SSRFError(f"도메인 주소를 확인할 수 없습니다: {host}")

    return raw_url, host, addresses[0]


class _PinnedResolver(AbstractResolver):
    """Resolver pinned to the already-validated public IP address."""

    def __init__(self, pinned_ip: str) -> None:
        self._pinned_ip = pinned_ip
        self._family = socket.AF_INET6 if ":" in pinned_ip else socket.AF_INET

    async def resolve(
        self, host: str, port: int = 0, family: socket.AddressFamily = socket.AF_UNSPEC
    ) -> list[dict[str, Any]]:
        return [
            {
                "hostname": host,
                "host": self._pinned_ip,
                "port": port,
                "family": self._family,
                "proto": 0,
                "flags": socket.AI_NUMERICHOST,
            }
        ]

    async def close(self) -> None:
        return None


async def request_public_single(
    url: str,
    pinned_ip: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    max_bytes: int = MAX_RESPONSE_BYTES,
    read_body: bool = True,
    timeout_s: float = FETCH_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Perform a single non-redirecting HTTP request pinned to validated IP."""
    # A new session per request is deliberate: the connector's resolver is
    # pinned to the IP that passed the SSRF check, so HA's shared session
    # (which resolves names itself) cannot be used without reopening DNS
    # rebinding. force_close keeps no sockets around between requests.
    connector = aiohttp.TCPConnector(resolver=_PinnedResolver(pinned_ip), force_close=True)
    req_headers = {"User-Agent": USER_AGENT, **(headers or {})}
    timeout = aiohttp.ClientTimeout(total=timeout_s)
    async with aiohttp.ClientSession(connector=connector, timeout=timeout, trust_env=False) as session:
        async with session.request(
            method, url, headers=req_headers, allow_redirects=False
        ) as resp:
            status = resp.status
            reason = resp.reason or ""
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            location = resp.headers.get("Location") if 300 <= status < 400 else None
            text = ""
            if read_body and not location and method != "HEAD" and status not in (204, 205, 304):
                chunks: list[bytes] = []
                total = 0
                async for chunk in resp.content.iter_chunked(65536):
                    total += len(chunk)
                    if total > max_bytes:
                        raise SSRFError(
                            f"응답 크기가 제한({max(1, max_bytes // (1024 * 1024))}MB)을 초과했습니다."
                        )
                    chunks.append(chunk)
                text = b"".join(chunks).decode("utf-8", errors="replace")
            return {
                "status": status,
                "statusText": reason,
                "headers": resp_headers,
                "location": location,
                "text": text,
            }


async def fetch_public(
    raw_url: str,
    outbound,
    *,
    headers: dict[str, str] | None = None,
    max_hops: int = 5,
    max_bytes: int = MAX_RESPONSE_BYTES,
    trace: bool = False,
) -> dict[str, Any]:
    """Follow redirects hop-by-hop with SSRF validation, IP pinning, and outbound pacing."""
    cleaned = raw_url.strip()
    if not cleaned.lower().startswith(("http://", "https://")):
        cleaned = "https://" + cleaned
    current_url = cleaned
    seen: set[str] = set()
    chain: list[dict[str, Any]] = []

    for hop in range(max_hops + 1):
        parsed = urlsplit(current_url)
        no_frag = parsed._replace(fragment="").geturl()
        if no_frag in seen:
            raise SSRFError("반복 리다이렉트 / Redirect loop.")
        seen.add(no_frag)

        hostname = (parsed.hostname or "").lower().strip("[]").rstrip(".")
        if not hostname:
            raise SSRFError("올바른 URL 형식이 아닙니다.")

        async def _step(observe):
            _, _, pinned_ip = await resolve_public_target(no_frag)
            res = await request_public_single(
                no_frag,
                pinned_ip,
                method="GET",
                headers=headers,
                max_bytes=max_bytes,
                read_body=not trace,
            )
            observe(res["status"], res["headers"].get("retry-after"))
            return res

        result = await outbound.run(hostname, _step)
        chain.append(
            {
                "hop": hop + 1,
                "url": no_frag,
                "status": result["status"],
                "statusText": result["statusText"],
            }
        )
        location = result.get("location")
        if not location:
            return {**result, "chain": chain, "finalUrl": no_frag}
        if hop < max_hops:
            current_url = urljoin(no_frag, location)

    raise SSRFError("리다이렉트 횟수 제한을 초과했습니다.")
