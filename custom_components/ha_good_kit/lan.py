"""LAN utilities (Wake-on-LAN, TCP port check) and public SSL/TLS inspector."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import hashlib
import ipaddress
import re
import socket
import ssl
import time
from typing import Any
from urllib.parse import urlsplit

from .const import USER_AGENT
from .outbound import OutboundBusy, RunBlocking, run_blocking
from .ssrf import request_public_single, resolve_public_target


def build_magic_packet(mac_address: str) -> bytes:
    clean = re.sub(r"[:-]", "", str(mac_address or "").strip())
    if not re.fullmatch(r"[0-9a-fA-F]{12}", clean):
        raise ValueError("올바른 MAC 주소 형식이 아닙니다 (예: AA:BB:CC:DD:EE:FF)")
    mac_bytes = bytes.fromhex(clean)
    return b"\xff" * 6 + mac_bytes * 16


def is_lan_address(ip: str) -> bool:
    """Allow RFC1918 / ULA LAN addresses while excluding Supervisor internal 172.30.32.0/23."""
    try:
        addr = ipaddress.ip_address(ip.strip())
    except ValueError:
        return False
    if isinstance(addr, ipaddress.IPv4Address):
        a, b, c = addr.packed[0], addr.packed[1], addr.packed[2]
        if a == 172 and b == 30 and c in (32, 33):
            return False
        return a == 10 or (a == 192 and b == 168) or (a == 172 and 16 <= b <= 31)
    return addr.exploded[:2].lower() in ("fc", "fd")


def send_wake_on_lan_sync(
    mac_address: str, broadcast_ip: str = "255.255.255.255", port: int = 9
) -> dict[str, Any]:
    if not isinstance(mac_address, str):
        raise ValueError("MAC 주소를 입력해 주세요.")
    packet = build_magic_packet(mac_address)
    ip = str(broadcast_ip or "255.255.255.255").strip()
    try:
        parsed_ip = ipaddress.ip_address(ip)
    except ValueError as exc:
        raise ValueError("브로드캐스트 주소는 올바른 IPv4 형식이어야 합니다.") from exc
    if not isinstance(parsed_ip, ipaddress.IPv4Address) or not (
        ip == "255.255.255.255" or is_lan_address(ip)
    ):
        raise ValueError("브로드캐스트 주소는 올바른 IPv4 형식이어야 합니다.")
    p = int(port)
    if p < 1 or p > 65535:
        raise ValueError("포트는 1~65535 사이의 정수여야 합니다.")

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.sendto(packet, (ip, p))
    return {
        "mac": mac_address.upper(),
        "broadcastIp": ip,
        "port": p,
        "bytes": len(packet),
    }


async def check_tcp_port(host: str, port: int, timeout_ms: int = 2500) -> dict[str, Any]:
    h = str(host or "").strip()
    if not h or len(h) > 253 or any(ch.isspace() for ch in h):
        raise ValueError("올바른 호스트명 또는 IP 주소를 입력해 주세요.")
    p = int(port)
    if p < 1 or p > 65535:
        raise ValueError("포트는 1~65535 사이의 정수여야 합니다.")

    loop = asyncio.get_running_loop()
    try:
        ipaddress.ip_address(h)
        addrs = [h]
    except ValueError:
        infos = await loop.getaddrinfo(h, p, type=socket.SOCK_STREAM)
        addrs = [info[4][0] for info in infos]

    if not addrs or any(not is_lan_address(a) for a in addrs):
        raise ValueError("LAN의 사설 주소만 점검할 수 있습니다.")

    start = time.monotonic()
    timeout_s = min(5.0, max(0.5, timeout_ms / 1000.0))
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(addrs[0], p), timeout=timeout_s
        )
        writer.close()
        await writer.wait_closed()
        return {
            "host": h,
            "port": p,
            "open": True,
            "latencyMs": int((time.monotonic() - start) * 1000),
        }
    except TimeoutError:
        return {
            "host": h,
            "port": p,
            "open": False,
            "latencyMs": int((time.monotonic() - start) * 1000),
            "error": "연결 시간 초과",
        }
    except OSError as exc:
        return {
            "host": h,
            "port": p,
            "open": False,
            "latencyMs": int((time.monotonic() - start) * 1000),
            "error": exc.strerror or str(exc),
        }


def _inspect_tls_sync(host: str, pinned_ip: str, port: int) -> dict[str, Any]:
    is_ip = False
    try:
        ipaddress.ip_address(host.strip("[]"))
        is_ip = True
    except ValueError:
        pass

    # First check verification status, then fetch full certificate details
    authorized = True
    auth_error: str | None = None
    ctx_verify = ssl.create_default_context()
    try:
        with socket.create_connection((pinned_ip, port), timeout=8.0) as raw_sock:
            with ctx_verify.wrap_socket(raw_sock, server_hostname=None if is_ip else host) as ssock:
                cert = ssock.getpeercert()
                der = ssock.getpeercert(binary_form=True)
                protocol = ssock.version() or ""
                cipher = ssock.cipher()
    except ssl.SSLCertVerificationError as exc:
        authorized = False
        auth_error = str(exc.verify_message or exc)
        ctx_unverified = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx_unverified.check_hostname = False
        ctx_unverified.verify_mode = ssl.CERT_NONE
        with socket.create_connection((pinned_ip, port), timeout=8.0) as raw_sock:
            with ctx_unverified.wrap_socket(
                raw_sock, server_hostname=None if is_ip else host
            ) as ssock:
                cert = ssock.getpeercert() or {}
                der = ssock.getpeercert(binary_form=True)
                protocol = ssock.version() or ""
                cipher = ssock.cipher()

    if not der:
        raise ValueError("서버에서 TLS 인증서를 반환하지 않았습니다.")

    fp = ":".join(f"{b:02X}" for b in hashlib.sha256(der).digest())
    subject_dict = dict(x[0] for x in cert.get("subject", ()) if x)
    issuer_dict = dict(x[0] for x in cert.get("issuer", ()) if x)
    valid_from = cert.get("notBefore", "")
    valid_to = cert.get("notAfter", "")
    days_remaining = None
    if valid_to:
        try:
            dt = datetime.fromtimestamp(ssl.cert_time_to_seconds(valid_to), tz=timezone.utc)
            days_remaining = int((dt - datetime.now(timezone.utc)).total_seconds() // 86400)
        except ValueError:
            days_remaining = None
    san_list = [f"{t}:{v}" for t, v in cert.get("subjectAltName", ())]

    return {
        "host": host,
        "port": port,
        "authorized": authorized,
        "authError": auth_error,
        "protocol": protocol,
        "cipher": cipher[0] if cipher else "",
        "subject": subject_dict.get("commonName", ""),
        "issuer": issuer_dict.get("organizationName") or issuer_dict.get("commonName", ""),
        "validFrom": valid_from,
        "validTo": valid_to,
        "daysRemaining": days_remaining,
        "san": ", ".join(san_list),
        "fingerprint256": fp,
    }


async def inspect_ssl(
    raw_host: str, port: int, outbound, run_blocking: RunBlocking = run_blocking
) -> dict[str, Any]:
    inp = str(raw_host or "").strip()
    if not inp:
        raise ValueError("도메인을 입력해 주세요.")
    cleaned = re.sub(r"^https?://", "", inp, flags=re.IGNORECASE)
    parsed = urlsplit("https://" + cleaned)
    clean_host = (parsed.hostname or "").strip("[]")
    p = int(port)
    if not clean_host:
        raise ValueError("도메인을 입력해 주세요.")
    if p < 1 or p > 65535:
        raise ValueError("올바른 포트 번호가 아닙니다.")

    security_headers: dict[str, str | None] = {}
    head: dict[str, Any] = {"status": None, "retry_after": None}

    async def _ssl_step(observe):
        _, _, pinned = await resolve_public_target(f"https://{clean_host}:{p}")
        info = await run_blocking(_inspect_tls_sync, clean_host, pinned, p)
        # The HEAD request for security headers runs inside the same outbound
        # slot. A second outbound.run() for the same host would always land in
        # the per-host gap and the headers would never be fetched.
        await asyncio.sleep(1.0)
        try:
            res = await request_public_single(
                f"https://{clean_host}:{p}/",
                pinned,
                method="HEAD",
                headers={"User-Agent": USER_AGENT},
                read_body=False,
                timeout_s=6.0,
            )
        except Exception:  # noqa: BLE001 - headers are optional extras
            return info
        head["status"] = res["status"]
        for hdr in (
            "strict-transport-security",
            "content-security-policy",
            "x-frame-options",
            "x-content-type-options",
            "referrer-policy",
            "permissions-policy",
            "server",
        ):
            security_headers[hdr] = res["headers"].get(hdr)
        try:
            observe(res["status"], res["headers"].get("retry-after"))
        except OutboundBusy as exc:
            head["retry_after"] = exc.seconds
        return info

    cert_info = await outbound.run(clean_host, _ssl_step)
    http_status: int | None = head["status"]
    header_retry_after: int | None = head["retry_after"]

    return {
        **cert_info,
        "httpStatus": http_status,
        "securityHeaders": security_headers,
        "headerRetryAfter": header_retry_after,
    }
