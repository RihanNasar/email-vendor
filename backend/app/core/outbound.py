"""Calls to addresses that a client typed in: their TMS, a carrier, a chat channel.

This server can reach things its clients cannot, such as the machines next to it and the cloud's own settings address.
So every address is looked up first, only public ones are allowed, and the call goes to exactly the address that was
checked. Redirects are not followed, because they would lead around that check.
"""

import ipaddress
import socket
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Optional
from urllib.parse import urlsplit

import httpx

from app.core.config import settings

MAX_ANSWER = 5 * 1024 * 1024
# IPv4 addresses packed into IPv6: these look public whatever they hide.
_WRAPPED = [ipaddress.ip_network(n) for n in ("64:ff9b::/96", "64:ff9b:1::/48", "2002::/16", "2001::/32")]


class Unreachable(Exception):
    """The message is for the person who set up the connection. status is None when there was no answer at all."""

    def __init__(self, message: str, status: Optional[int] = None):
        super().__init__(message)
        self.status = status


@dataclass
class Answer:
    status: int
    headers: Mapping[str, str]
    content: bytes

    def json(self) -> Any:
        import json

        try:
            return json.loads(self.content)
        except ValueError:
            raise Unreachable("The answer was not in a form we can read (JSON)", self.status) from None


def check_url(url: str) -> str:
    """The host. Raises ValueError with a message for whoever typed it."""
    try:
        parts = urlsplit(url)
        host, _ = parts.hostname, parts.port
    except ValueError:
        raise ValueError("That is not a web address") from None
    schemes = ("https", "http") if settings.allow_private_connections else ("https",)
    if parts.scheme not in schemes or not host:
        raise ValueError("The address has to start with https://")
    if parts.username or parts.password:
        raise ValueError("Leave the user name and password out of the address")
    return host


def _public(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%")[0])
    ip = getattr(ip, "ipv4_mapped", None) or ip
    if ip.version == 6 and any(ip in net for net in _WRAPPED):
        return False
    return ip.is_global and not ip.is_multicast


def _lookup(host: str, port: int) -> str:
    try:
        found = [str(row[4][0]) for row in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]
    except (OSError, UnicodeError):
        raise Unreachable(f"There is no server called {host}") from None
    if not settings.allow_private_connections and not all(_public(a) for a in found):
        raise Unreachable(f"{host} is not a public address, so we do not connect to it")
    return found[0]


def request(
    method: str,
    url: str,
    *,
    headers: Optional[Mapping[str, str]] = None,
    params: Optional[Mapping[str, Any]] = None,
    content: Optional[bytes] = None,
    data: Optional[Mapping[str, str]] = None,
    timeout: float = 20,
    limit: int = MAX_ANSWER,
) -> Answer:
    """Any answer is returned, also a refusal. Raises Unreachable when there is none."""
    try:
        host = check_url(url)
    except ValueError as exc:
        raise Unreachable(str(exc)) from None
    target = httpx.URL(url)
    port = target.port or (443 if target.scheme == "https" else 80)
    address = _lookup(host, port)
    shown = f"[{host}]" if ":" in host else host
    sent = {"User-Agent": "Purser/2", **(headers or {}), "Host": shown if target.port is None else f"{shown}:{port}"}
    try:
        with (
            httpx.Client(timeout=timeout, follow_redirects=False, trust_env=False) as client,
            client.stream(
                method,
                target.copy_with(host=address),
                headers=sent,
                params=params,
                content=content,
                data=data,
                extensions={"sni_hostname": host},  # the certificate has to be for the name, not the number
            ) as response,
        ):
            body = bytearray()
            for chunk in response.iter_bytes():
                body += chunk
                if len(body) > limit:
                    raise Unreachable(f"The answer from {host} is too large", response.status_code)
            return Answer(response.status_code, response.headers, bytes(body))
    except httpx.TimeoutException:
        raise Unreachable(f"{host} did not answer in time") from None
    except httpx.HTTPError as exc:
        why = "Its security certificate is not in order" if "CERTIFICATE" in str(exc).upper() else "Try again later"
        raise Unreachable(f"Could not connect to {host}. {why}.") from None
    except (httpx.InvalidURL, ValueError, UnicodeError):
        raise Unreachable("That address or one of the headers contains characters that are not allowed") from None
