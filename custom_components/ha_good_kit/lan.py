"""LAN utilities (Wake-on-LAN, TCP port check, ping) and public SSL/TLS inspector."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import hashlib
import ipaddress
import os
import re
import shutil
import socket
import ssl
import struct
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


MAX_PORTS = 100
_PORT_PART_RE = re.compile(r"^(\d{1,5})(?:-(\d{1,5}))?$")


def parse_ports(value: Any) -> list[int]:
    """Parse [22, 80] or "22, 80, 8000-8010" into a de-duplicated port list (web UI rules)."""
    if isinstance(value, (list, tuple)):
        parts = [str(v).strip() for v in value]
    else:
        parts = re.split(r"[\s,;]+", str(value if value is not None else ""))
    ports: list[int] = []
    seen: set[int] = set()
    for part in filter(None, parts):
        m = _PORT_PART_RE.match(part)
        if not m:
            raise ValueError(f"포트 형식을 확인해 주세요: {part[:20]}")
        start = int(m.group(1))
        end = int(m.group(2)) if m.group(2) else start
        if start < 1 or end > 65535 or start > end:
            raise ValueError("포트는 1~65535 사이의 정수여야 합니다.")
        for p in range(start, end + 1):
            if p in seen:
                continue
            seen.add(p)
            ports.append(p)
            if len(ports) > MAX_PORTS:
                raise ValueError(f"한 번에 최대 {MAX_PORTS}개 포트까지 점검할 수 있습니다.")
    if not ports:
        raise ValueError("점검할 포트를 입력해 주세요.")
    return ports


async def _resolve_lan_host(host: str) -> tuple[str, str]:
    h = str(host or "").strip()
    if not h or len(h) > 253 or any(ch.isspace() for ch in h):
        raise ValueError("올바른 호스트명 또는 IP 주소를 입력해 주세요.")
    try:
        ipaddress.ip_address(h)
        addrs = [h]
    except ValueError:
        loop = asyncio.get_running_loop()
        try:
            infos = await loop.getaddrinfo(h, None, type=socket.SOCK_STREAM)
        except OSError as exc:
            raise ValueError("호스트 이름을 찾을 수 없습니다.") from exc
        addrs = [info[4][0] for info in infos]
    if not addrs or any(not is_lan_address(a) for a in addrs):
        raise ValueError("LAN의 사설 주소만 점검할 수 있습니다.")
    return h, addrs[0]


async def _connect_once(address: str, port: int, timeout_s: float) -> dict[str, Any]:
    start = time.monotonic()
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(address, port), timeout=timeout_s)
        writer.close()
        try:
            await writer.wait_closed()
        except OSError:
            pass
        return {"port": port, "open": True, "latencyMs": int((time.monotonic() - start) * 1000)}
    except TimeoutError:
        error = "연결 시간 초과"
    except OSError as exc:
        error = exc.strerror or str(exc)
    return {"port": port, "open": False, "latencyMs": int((time.monotonic() - start) * 1000), "error": error}


async def check_tcp_ports(
    host: str, ports_value: Any, timeout_ms: int = 2500, concurrency: int = 20
) -> dict[str, Any]:
    """Check several TCP ports on one LAN host, a few at a time."""
    ports = parse_ports(ports_value)
    h, address = await _resolve_lan_host(host)
    timeout_s = min(5.0, max(0.5, timeout_ms / 1000.0))
    sem = asyncio.Semaphore(concurrency)

    async def _one(p: int) -> dict[str, Any]:
        async with sem:
            return await _connect_once(address, p, timeout_s)

    results = await asyncio.gather(*(_one(p) for p in ports))
    return {
        "host": h,
        "address": address,
        "results": list(results),
        "openCount": sum(1 for r in results if r["open"]),
    }


class PingUnavailable(Exception):
    """Neither an unprivileged ICMP socket nor a ping binary can be used."""


PING_UNAVAILABLE_MSG = "이 시스템에서 ICMP 핑을 보낼 권한이 없습니다."


def is_pingable_address(ip: str) -> bool:
    """Unicast targets only: no multicast, broadcast or unspecified addresses."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if addr.is_multicast or addr.is_unspecified:
        return False
    return not (isinstance(addr, ipaddress.IPv4Address) and (addr.packed[0] == 0 or addr.packed[0] >= 224))


def _icmp_checksum(data: bytes) -> int:
    if len(data) % 2:
        data += b"\0"
    total = sum(struct.unpack(f"!{len(data) // 2}H", data))
    total = (total >> 16) + (total & 0xFFFF)
    total += total >> 16
    return ~total & 0xFFFF


async def _ping_icmp_socket(address: str, count: int, timeout_s: float) -> list[dict[str, Any]]:
    """Echo requests over an unprivileged ICMP datagram socket (Linux ping_group_range)."""
    v6 = ":" in address
    try:
        sock = socket.socket(
            socket.AF_INET6 if v6 else socket.AF_INET,
            socket.SOCK_DGRAM,
            socket.IPPROTO_ICMPV6 if v6 else socket.IPPROTO_ICMP,
        )
    except OSError as exc:
        raise PingUnavailable(str(exc)) from exc
    sock.setblocking(False)
    loop = asyncio.get_running_loop()
    echo_type, reply_type = (128, 129) if v6 else (8, 0)
    ident = int.from_bytes(os.urandom(2), "big")  # the kernel replaces it with the socket's id
    replies: list[dict[str, Any]] = []
    try:
        for i in range(count):
            seq = i + 1
            payload = b"good-tools-kit-ping" + bytes(37)
            header = struct.pack("!BBHHH", echo_type, 0, 0, ident, seq)
            packet = struct.pack("!BBHHH", echo_type, 0, _icmp_checksum(header + payload), ident, seq) + payload
            start = time.monotonic()
            try:
                await loop.sock_sendto(sock, packet, (address, 0))
            except PermissionError as exc:
                raise PingUnavailable(str(exc)) from exc
            except OSError as exc:
                # Unreachable network or host: count it as a lost reply.
                replies.append({"seq": seq, "timeMs": None, "ttl": None, "error": exc.strerror or str(exc)})
                await asyncio.sleep(max(0.0, 1.0 - (time.monotonic() - start)) if i < count - 1 else 0)
                continue
            elapsed: float | None = None
            deadline = start + timeout_s
            while (remaining := deadline - time.monotonic()) > 0:
                try:
                    data, _ = await asyncio.wait_for(loop.sock_recvfrom(sock, 2048), remaining)
                except TimeoutError:
                    break
                except OSError:
                    break
                if not v6 and data and data[0] >> 4 == 4:  # some kernels include the IP header
                    data = data[(data[0] & 0x0F) * 4 :]
                if len(data) >= 8:
                    rtype, _, _, _, rseq = struct.unpack("!BBHHH", data[:8])
                    if rtype == reply_type and rseq == seq:
                        elapsed = (time.monotonic() - start) * 1000
                        break
            replies.append({"seq": seq, "timeMs": round(elapsed, 3) if elapsed is not None else None, "ttl": None})
            if i < count - 1:
                await asyncio.sleep(max(0.0, 1.0 - (time.monotonic() - start)))
    finally:
        sock.close()
    return replies


_PING_LINE_RE = re.compile(r"seq=(\d+).*?ttl=(\d+).*?time[=<]([\d.]+)\s*ms", re.IGNORECASE)


def parse_ping_output(output: str, count: int) -> list[dict[str, Any]]:
    """Parse busybox ("seq=0 ttl=64 time=0.5 ms") and iputils ("icmp_seq=1 ...") output."""
    base = 1 if "icmp_seq=" in output else 0
    by_seq: dict[int, tuple[int, float]] = {}
    for line in output.splitlines():
        m = _PING_LINE_RE.search(line)
        if m and int(m.group(1)) not in by_seq:
            by_seq[int(m.group(1))] = (int(m.group(2)), float(m.group(3)))
    replies = []
    for i in range(count):
        hit = by_seq.get(base + i)
        replies.append({"seq": i + 1, "timeMs": hit[1] if hit else None, "ttl": hit[0] if hit else None})
    return replies


async def _ping_system(address: str, count: int, timeout_s: float) -> list[dict[str, Any]]:
    # shutil.which stats every PATH directory, so keep it off the event loop.
    binary = await run_blocking(shutil.which, "ping")
    if not binary:
        raise PingUnavailable("ping binary not found")
    wait = max(1, int(round(timeout_s)))
    args = [binary, "-n", "-c", str(count), "-W", str(wait), "-w", str(count + wait)]
    if ":" in address:
        args.insert(1, "-6")
    args.append(address)
    proc = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=count + wait + 3)
    except TimeoutError:
        proc.kill()
        await proc.wait()
        stdout, stderr = b"", b""
    out = stdout.decode("utf-8", "replace")
    err = stderr.decode("utf-8", "replace").lower()
    if proc.returncode not in (0, 1) and "seq=" not in out and (
        "permission" in err or "not permitted" in err or "socket" in err
    ):
        raise PingUnavailable(err.strip()[:200])
    return parse_ping_output(out, count)


def summarize_ping(host: str, address: str, method: str, replies: list[dict[str, Any]]) -> dict[str, Any]:
    times = [r["timeMs"] for r in replies if r["timeMs"] is not None]
    return {
        "host": host,
        "address": address,
        "method": method,
        "sent": len(replies),
        "received": len(times),
        "lossPct": round((1 - len(times) / len(replies)) * 100) if replies else 100,
        "minMs": round(min(times), 3) if times else None,
        "avgMs": round(sum(times) / len(times), 3) if times else None,
        "maxMs": round(max(times), 3) if times else None,
        "replies": replies,
    }


async def ping_host(host: str, count: int = 4, timeout_s: float = 2.0) -> dict[str, Any]:
    """ICMP ping any unicast host (LAN or internet). Echo requests carry no user data.

    Tries an unprivileged ICMP socket first, then the system ping binary.
    """
    h = str(host or "").strip()
    if not h or len(h) > 253 or any(ch.isspace() for ch in h) or h.startswith("-"):
        raise ValueError("올바른 호스트명 또는 IP 주소를 입력해 주세요.")
    try:
        n = int(count)
    except (TypeError, ValueError):
        n = 4
    n = min(10, max(1, n))
    try:
        ipaddress.ip_address(h)
        address = h
    except ValueError:
        loop = asyncio.get_running_loop()
        try:
            infos = await loop.getaddrinfo(h, None, type=socket.SOCK_RAW)
        except OSError as exc:
            raise ValueError("호스트 이름을 찾을 수 없습니다.") from exc
        v4 = [i[4][0] for i in infos if i[0] == socket.AF_INET]
        address = (v4 or [i[4][0] for i in infos])[0]
    if not is_pingable_address(address):
        raise ValueError("핑을 보낼 수 없는 주소입니다.")
    try:
        replies = await _ping_icmp_socket(address, n, timeout_s)
        method = "icmp"
    except PingUnavailable:
        try:
            replies = await _ping_system(address, n, timeout_s)
            method = "system"
        except PingUnavailable as exc:
            raise ValueError(PING_UNAVAILABLE_MSG) from exc
    return summarize_ping(h, address, method, replies)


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
