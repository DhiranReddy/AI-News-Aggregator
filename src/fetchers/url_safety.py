"""Network safety checks for user-configurable fetch URLs."""

import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit


async def assert_public_http_url(url: str) -> None:
    """Reject non-HTTP URLs and hosts resolving to non-public IP ranges.

    This check runs immediately before an outbound request, rather than only
    when a source is saved, so DNS changes cannot turn a previously safe host
    into an SSRF target later.
    """
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Only HTTP(S) URLs with a hostname can be fetched")
    hostname = parsed.hostname.lower()
    if hostname == "localhost" or hostname.endswith(".local"):
        raise ValueError("Refusing to fetch a local hostname")
    try:
        addresses = await asyncio.to_thread(
            socket.getaddrinfo,
            hostname,
            parsed.port or 443 if parsed.scheme == "https" else 80,
            type=socket.SOCK_STREAM,
        )
    except socket.gaierror as exc:
        raise ValueError(f"Could not resolve source hostname: {hostname}") from exc
    for _, _, _, _, sockaddr in addresses:
        if not ipaddress.ip_address(sockaddr[0]).is_global:
            raise ValueError("Refusing to fetch a private or local address")
