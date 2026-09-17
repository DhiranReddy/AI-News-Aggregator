"""Network safety checks for user-configurable fetch URLs."""

import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit

import httpx

MAX_REDIRECTS = 5


async def get_public(client: httpx.AsyncClient, url: str, **kwargs) -> httpx.Response:
    """GET a public URL, following redirects but re-checking every hop.

    httpx's own follow_redirects would skip the check on redirect targets,
    letting a public URL bounce the request into a private network — so the
    client must keep follow_redirects=False (httpx's default). Feeds do move
    (e.g. openai.com/blog/rss.xml now 307s), so refusing redirects outright
    silently breaks them.
    """
    for _ in range(MAX_REDIRECTS + 1):
        await assert_public_http_url(url)
        response = await client.get(url, **kwargs)
        location = response.headers.get("location")
        if not (response.is_redirect and location):
            return response
        url = str(response.url.join(location))
    raise httpx.TooManyRedirects("Too many redirects", request=response.request)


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
