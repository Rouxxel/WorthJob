"""Unit tests for the SSRF guard (security-critical; plan §4.5 and Phase 3 test list)."""

import ipaddress

import pytest

from src.services.retrieval import url_guard
from src.services.retrieval.url_guard import (
    DnsResolutionError,
    GuardedNetworkBackend,
    UrlBlockedError,
    check_url_shape,
    is_public_address,
    resolve_public,
)

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "127.255.255.254",
        "10.0.0.1",
        "172.16.0.1",
        "172.31.255.255",
        "192.168.1.1",
        "169.254.169.254",  # cloud metadata
        "100.64.0.1",  # carrier-grade NAT
        "0.0.0.0",
        "255.255.255.255",
        "224.0.0.1",  # multicast
        "192.0.2.10",  # documentation
        "198.18.0.1",  # benchmarking
        "::1",
        "::",
        "fe80::1",
        "fc00::1",
        "fd12:3456::1",
        "ff02::1",
        "::ffff:127.0.0.1",  # IPv4-mapped IPv6
        "::ffff:169.254.169.254",
        "::127.0.0.1",  # IPv4-compatible IPv6
        "2002:7f00:1::",  # 6to4 wrapping 127.0.0.1
        "64:ff9b::a00:1",  # NAT64 well-known prefix wrapping 10.0.0.1
        "2001:db8::1",  # documentation
    ],
)
def test_non_public_addresses_are_rejected(address):
    assert not is_public_address(ipaddress.ip_address(address))


@pytest.mark.parametrize("address", ["93.184.215.14", "8.8.8.8", "1.1.1.1", "2606:4700:4700::1111"])
def test_public_addresses_are_allowed(address):
    assert is_public_address(ipaddress.ip_address(address))


@pytest.mark.parametrize(
    ("url", "reason"),
    [
        ("file:///etc/passwd", "scheme_not_allowed"),
        ("ftp://example.com/x", "scheme_not_allowed"),
        ("gopher://example.com/", "scheme_not_allowed"),
        ("javascript:alert(1)", "scheme_not_allowed"),
        ("http://user:pass@example.com/", "credentials_in_url"),
        ("http://user@example.com/", "credentials_in_url"),
        ("http://example.com:8080/", "port_not_allowed"),
        ("https://example.com:22/", "port_not_allowed"),
        ("http://localhost/", "local_hostname"),
        ("http://LOCALHOST./", "local_hostname"),
        ("http://printer.local/", "local_hostname"),
        ("http://db.internal/", "local_hostname"),
        ("http://router.home.arpa/", "local_hostname"),
        ("http://127.0.0.1/", "non_public_address"),
        ("http://0.0.0.0/", "non_public_address"),
        ("http://169.254.169.254/latest/meta-data/", "non_public_address"),
        ("http://[::1]/", "non_public_address"),
        ("http://[::ffff:10.0.0.1]/", "non_public_address"),
        ("http:///nohost", "missing_host"),
        ("http://[::1/", "malformed_url"),
    ],
)
def test_url_shape_rejections(url, reason):
    with pytest.raises(UrlBlockedError) as error:
        check_url_shape(url)
    assert error.value.reason == reason


@pytest.mark.parametrize(
    "url",
    [
        "https://jobs.example.com/a?b=1",
        "http://example.com/",
        "https://example.com:443/x",
        "http://93.184.215.14/",
    ],
)
def test_url_shape_accepts_public_web_urls(url):
    assert check_url_shape(url).hostname


def _resolver(mapping):
    async def resolve(host, _port):
        return mapping.get(host, [])

    return resolve


@pytest.mark.parametrize(
    "answers",
    [
        ["127.0.0.1"],
        ["10.0.0.5"],
        ["169.254.169.254"],
        ["93.184.215.14", "10.0.0.5"],  # mixed answers are rejected
        ["::ffff:127.0.0.1"],
        ["not-an-ip"],
    ],
)
async def test_resolution_to_non_public_addresses_is_blocked(answers):
    with pytest.raises(UrlBlockedError):
        await resolve_public("evil.example", 443, _resolver({"evil.example": answers}))


async def test_encoded_ip_hostnames_are_checked_after_resolution():
    # "2130706433", "0x7f.1" and "017700000001" are alternative spellings of 127.0.0.1;
    # whatever the OS resolver turns them into, the resolved address is what's checked.
    resolver = _resolver(
        {"2130706433": ["127.0.0.1"], "0x7f.1": ["127.0.0.1"], "017700000001": ["127.0.0.1"]}
    )
    for host in ("2130706433", "0x7f.1", "017700000001"):
        with pytest.raises(UrlBlockedError):
            await resolve_public(host, 80, resolver)


async def test_unresolvable_host():
    with pytest.raises(DnsResolutionError):
        await resolve_public("nothing.example", 443, _resolver({}))


async def test_public_resolution_passes():
    assert await resolve_public(
        "ok.example", 443, _resolver({"ok.example": ["93.184.215.14"]})
    ) == ["93.184.215.14"]


class _RecordingInner:
    """Fake socket backend that records where connections go."""

    def __init__(self):
        self.calls = []

    async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        self.calls.append((host, port))
        return "stream"

    async def sleep(self, seconds):
        self.calls.append(("sleep", seconds))


async def test_backend_pins_the_validated_ip():
    """DNS rebinding defence: the socket connects to the IP that was validated, not the name."""
    answers = iter([["93.184.215.14"], ["127.0.0.1"]])

    async def rebinding_resolver(_host, _port):
        return next(answers)

    inner = _RecordingInner()
    backend = GuardedNetworkBackend(resolver=rebinding_resolver, inner=inner)
    assert await backend.connect_tcp("rebind.example", 443) == "stream"
    assert inner.calls == [("93.184.215.14", 443)]
    with pytest.raises(UrlBlockedError):
        await backend.connect_tcp("rebind.example", 443)  # second lookup now points to loopback
    assert inner.calls == [("93.184.215.14", 443)]


async def test_backend_rejects_other_ports_and_unix_sockets():
    backend = GuardedNetworkBackend(
        resolver=_resolver({"a.example": ["93.184.215.14"]}), inner=_RecordingInner()
    )
    with pytest.raises(UrlBlockedError):
        await backend.connect_tcp("a.example", 6379)
    with pytest.raises(UrlBlockedError):
        await backend.connect_unix_socket("/var/run/docker.sock")
    await backend.sleep(0)


def test_guarded_transport_ignores_environment_proxies(monkeypatch):
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:3128")
    transport = url_guard.GuardedTransport()
    pool = transport._pool  # pylint: disable=protected-access
    assert isinstance(pool._network_backend, GuardedNetworkBackend)  # pylint: disable=protected-access
    assert pool._proxy is None  # pylint: disable=protected-access


async def test_system_resolver_dedupes_and_strips_scope(monkeypatch):
    import asyncio
    import socket

    loop = asyncio.get_running_loop()

    async def fake_getaddrinfo(host, port, type=0):  # noqa: A002 - mirrors the stdlib signature
        return [
            (socket.AF_INET6, type, 6, "", ("fe80::1%eth0", port, 0, 0)),
            (socket.AF_INET, type, 6, "", ("93.184.215.14", port)),
            (socket.AF_INET, type, 6, "", ("93.184.215.14", port)),
        ]

    monkeypatch.setattr(loop, "getaddrinfo", fake_getaddrinfo)
    assert await url_guard.system_resolver("a.example", 443) == ["fe80::1", "93.184.215.14"]

    async def failing(host, port, type=0):  # noqa: A002
        raise socket.gaierror("no such host")

    monkeypatch.setattr(loop, "getaddrinfo", failing)
    with pytest.raises(DnsResolutionError):
        await url_guard.system_resolver("missing.example", 443)
