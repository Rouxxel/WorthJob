"""
#############################################################################
### SSRF guard file
###
### @file url_guard.py
### @author WorthJob team
### @date 2026
#############################################################################

Server-side request forgery (SSRF) protection for job retrieval (PRD §17,
plan §4.5). Every outbound fetch goes through these layers:

1. ``check_url_shape``: http/https only, no ``user:pass@``, ports 80/443
   only, a hostname is required, and obvious local names (``localhost``,
   ``*.local``, ``*.internal``) or non-public literal IPs are rejected.
2. ``GuardedNetworkBackend`` (plugged into httpx/httpcore): when a
   connection is opened, the hostname is resolved, **every** resolved
   address must be public, and the socket connects to the validated IP
   itself. There is no second lookup, so DNS rebinding cannot swap in a
   private address between the check and the connection (IP pinning).
   TLS still verifies the certificate against the original hostname (SNI).
3. The fetcher (``fetcher.py``) re-runs layer 1 for every redirect hop, and
   layer 2 runs for every new connection.

"Public" means ``ipaddress.is_global`` and not multicast, after unwrapping
IPv4-mapped/compatible IPv6. That excludes loopback, private, link-local
(including cloud metadata ``169.254.169.254``), carrier-grade NAT,
reserved, documentation and unspecified ranges.
"""

# Native imports
import asyncio
import ipaddress
import socket
from collections.abc import Awaitable, Callable, Iterable
from typing import Optional
from urllib.parse import SplitResult, urlsplit

# Third-party imports
import httpcore
import httpx

"""VARIABLES-----------------------------------------------------------"""
ALLOWED_SCHEMES = {"http": 80, "https": 443}
ALLOWED_PORTS = frozenset({80, 443})
LOCAL_NAME_SUFFIXES = (".localhost", ".local", ".internal", ".home.arpa", ".lan")
LOCAL_NAMES = frozenset({"localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback"})

_NAT64_PREFIX = ipaddress.ip_network("64:ff9b::/96")

IpAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
Resolver = Callable[[str, int], Awaitable[list[str]]]
AddressPolicy = Callable[[IpAddress], bool]


class UrlBlockedError(Exception):
    """The URL or one of its resolved addresses is not allowed (never fetched)."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class DnsResolutionError(Exception):
    """The hostname could not be resolved."""


"""METHODS-----------------------------------------------------------"""


def _unwrap(address: IpAddress) -> IpAddress:
    """Map IPv4-mapped (``::ffff:a.b.c.d``) and IPv4-compatible IPv6 to IPv4."""
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped is not None:
            return address.ipv4_mapped
        if address.sixtofour is not None:
            return address.sixtofour
        packed = address.packed
        if address in _NAT64_PREFIX:
            # NAT64 (RFC 6052) embeds an IPv4 address in the last 32 bits
            return ipaddress.IPv4Address(packed[12:])
        if packed[:12] == bytes(12) and packed[12:] != bytes(4):
            return ipaddress.IPv4Address(packed[12:])
    return address


def is_public_address(address: IpAddress) -> bool:
    """
    Tell whether an address is safe to connect to.

    Parameters:
        address (IPv4Address | IPv6Address): Resolved address.

    Returns:
        bool: True only for globally routable unicast addresses.
    """
    address = _unwrap(address)
    return bool(address.is_global and not address.is_multicast)


def check_url_shape(url: str) -> SplitResult:
    """
    Validate a URL before any network activity (also used for every redirect hop).

    Parameters:
        url (str): Absolute URL.

    Returns:
        SplitResult: The parsed URL.

    Raises:
        UrlBlockedError: With a short machine-readable reason.
    """
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        raise UrlBlockedError("malformed_url") from None
    scheme = parts.scheme.lower()
    if scheme not in ALLOWED_SCHEMES:
        raise UrlBlockedError("scheme_not_allowed")
    if parts.username is not None or parts.password is not None:
        raise UrlBlockedError("credentials_in_url")
    effective_port = port if port is not None else ALLOWED_SCHEMES[scheme]
    if effective_port not in ALLOWED_PORTS:
        raise UrlBlockedError("port_not_allowed")
    host = (parts.hostname or "").rstrip(".").lower()
    if not host:
        raise UrlBlockedError("missing_host")
    if host in LOCAL_NAMES or host.endswith(LOCAL_NAME_SUFFIXES):
        raise UrlBlockedError("local_hostname")
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is not None and not is_public_address(literal):
        raise UrlBlockedError("non_public_address")
    return parts


async def system_resolver(host: str, port: int) -> list[str]:
    """
    Resolve a hostname with the operating system resolver.

    Returns:
        list[str]: Unique addresses in resolver order.

    Raises:
        DnsResolutionError: When the name doesn't resolve.
    """
    loop = asyncio.get_running_loop()
    try:
        infos = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as exc:
        raise DnsResolutionError(host) from exc
    addresses: list[str] = []
    for info in infos:
        address = str(info[4][0]).split("%", 1)[0]
        if address not in addresses:
            addresses.append(address)
    return addresses


async def resolve_public(
    host: str,
    port: int,
    resolver: Resolver = system_resolver,
    policy: AddressPolicy = is_public_address,
) -> list[str]:
    """
    Resolve ``host`` and require that **every** address is allowed.

    Mixed answers (one public, one private) are rejected, because an
    attacker-controlled DNS server could otherwise steer the connection.

    Returns:
        list[str]: The validated addresses.

    Raises:
        DnsResolutionError: No addresses.
        UrlBlockedError: Any address fails the policy.
    """
    addresses = await resolver(host, port)
    if not addresses:
        raise DnsResolutionError(host)
    for address in addresses:
        try:
            parsed = ipaddress.ip_address(address)
        except ValueError:
            raise UrlBlockedError("invalid_resolved_address") from None
        if not policy(parsed):
            raise UrlBlockedError("non_public_address")
    return addresses


class GuardedNetworkBackend(httpcore.AsyncNetworkBackend):
    """
    httpcore network backend that resolves, validates and pins connections.

    Parameters:
        resolver (Resolver): Name resolution (injectable for tests).
        policy (AddressPolicy): Allowed-address rule (tests may allow loopback).
        inner (httpcore.AsyncNetworkBackend | None): Socket implementation.
    """

    def __init__(
        self,
        resolver: Resolver = system_resolver,
        policy: AddressPolicy = is_public_address,
        inner: Optional[httpcore.AsyncNetworkBackend] = None,
    ):
        self._resolver = resolver
        self._policy = policy
        self._inner = inner or httpcore.AnyIOBackend()

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: Optional[float] = None,
        local_address: Optional[str] = None,
        socket_options: Optional[Iterable] = None,
    ) -> httpcore.AsyncNetworkStream:
        """Resolve and validate ``host``, then connect to the first validated IP."""
        if port not in ALLOWED_PORTS:
            raise UrlBlockedError("port_not_allowed")
        addresses = await resolve_public(host, port, self._resolver, self._policy)
        return await self._inner.connect_tcp(
            addresses[0],
            port,
            timeout=timeout,
            local_address=local_address,
            socket_options=socket_options,
        )

    async def connect_unix_socket(self, path, timeout=None, socket_options=None):
        """Unix sockets are never allowed for retrieval."""
        raise UrlBlockedError("unix_socket_not_allowed")

    async def sleep(self, seconds: float) -> None:
        """Delegate sleeping to the inner backend."""
        await self._inner.sleep(seconds)


class GuardedTransport(httpx.AsyncHTTPTransport):
    """
    httpx transport whose connections all go through ``GuardedNetworkBackend``.

    Environment proxies are ignored (``trust_env=False``) so a proxy can't
    bypass the address checks. HTTP/1.1 only; certificate verification on.
    """

    def __init__(
        self,
        resolver: Resolver = system_resolver,
        policy: AddressPolicy = is_public_address,
        inner: Optional[httpcore.AsyncNetworkBackend] = None,
    ):
        super().__init__(trust_env=False, retries=0)
        # httpx 0.28 has no public hook for the network backend, so the pool is rebuilt here
        self._pool = httpcore.AsyncConnectionPool(
            ssl_context=httpx.create_ssl_context(trust_env=False),
            max_connections=10,
            max_keepalive_connections=0,
            http1=True,
            http2=False,
            network_backend=GuardedNetworkBackend(resolver, policy, inner),
        )
