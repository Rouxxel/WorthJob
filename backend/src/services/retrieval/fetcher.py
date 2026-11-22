"""
#############################################################################
### Job page fetcher file
###
### @file fetcher.py
### @author WorthJob team
### @date 2026
#############################################################################

Retrieves a job advertisement page safely (PRD §14 step 3, §17, plan §4.5).

* Every connection goes through the SSRF guard (``GuardedTransport``).
* Redirects are followed **manually** (``FETCH_MAX_REDIRECTS``); each hop's
  URL shape is re-checked, and each new connection is re-resolved and
  re-validated by the guard.
* Timeouts: per connect/read (``FETCH_TIMEOUT_SECONDS``) and overall
  (``FETCH_TOTAL_TIMEOUT_SECONDS``). Bodies are streamed and cut off above
  ``FETCH_MAX_BYTES``.
* Only HTML/XHTML/plain-text responses are accepted.
* No cookies are sent or kept; there's no authentication and no attempt to
  get around blocks. Login walls, 401/403/429 and bot challenges produce a
  ``blocked`` outcome so the user can paste the description instead.
* An honest User-Agent (``FETCH_USER_AGENT``) identifies WorthJob.
"""

# Native imports
import asyncio
import hashlib
from dataclasses import dataclass, field
from typing import Literal, Optional
from urllib.parse import urljoin

# Third-party imports
import httpx

# Other files imports
from src.core_specs.configuration.settings import get_settings
from src.services.retrieval.url_guard import (
    DnsResolutionError,
    GuardedTransport,
    UrlBlockedError,
    check_url_shape,
)

"""VARIABLES-----------------------------------------------------------"""
ALLOWED_CONTENT_TYPES = ("text/html", "application/xhtml+xml", "text/plain")
REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
BLOCKED_STATUSES = frozenset({401, 403, 407, 429, 451})
# Specific bot-challenge page markers only (job pages often embed reCAPTCHA on apply forms,
# so generic words like "captcha" would cause false positives). Near-empty pages are caught
# later by the extraction step's minimum-text rule.
CHALLENGE_MARKERS = (
    "cf-challenge",
    "challenge-platform",
    "<title>just a moment...</title>",
    "attention required! | cloudflare",
    "verify you are human",
    "are you a robot",
    "px-captcha",
)

Outcome = Literal[
    "ok", "blocked", "not_found", "too_large", "unsupported", "unreachable", "forbidden_address"
]


@dataclass
class FetchResult:
    """Result of a fetch. Only ``outcome == "ok"`` carries content."""

    outcome: Outcome
    final_url: str
    status_code: Optional[int] = None
    content_type: Optional[str] = None
    text: str = ""
    content_hash: Optional[str] = None
    reason: str = ""
    redirects: list[str] = field(default_factory=list)


def _content_type(response: httpx.Response) -> str:
    return response.headers.get("content-type", "").split(";", 1)[0].strip().lower()


# Plain-text access/browser-check pages (as returned by remote extractors), several languages.
# Checked only on the first 1,500 characters of extracted text, where an ad would have its title.
BLOCK_TEXT_MARKERS = (
    "no podemos identificar tu navegador",
    "comprueba que javascript",
    "habilita javascript",
    "elemental, querido watson",
    "we can't identify your browser",
    "we can not identify your browser",
    "please enable javascript",
    "please enable cookies",
    "enable javascript and cookies",
    "bitte aktivieren sie javascript",
    "access denied",
    "zugriff verweigert",
    "acceso denegado",
    "sign in to view",
    "join to see this job",
    "unusual traffic",
    "verify you are human",
    "are you a robot",
)


def looks_like_block_text(text: str) -> bool:
    """Heuristic for access-denied or browser-check pages in extracted plain text."""
    head = text[:1500].lower()
    return any(marker in head for marker in BLOCK_TEXT_MARKERS)


def looks_like_challenge(text: str) -> bool:
    """Heuristic for bot challenges and access-denied pages (checked on the first 20 KB)."""
    head = text[:20000].lower()
    return any(marker in head for marker in CHALLENGE_MARKERS)


async def _read_limited(response: httpx.Response, max_bytes: int) -> Optional[bytes]:
    declared = response.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > max_bytes:
        return None
    chunks: list[bytes] = []
    size = 0
    async for chunk in response.aiter_bytes():
        size += len(chunk)
        if size > max_bytes:
            return None
        chunks.append(chunk)
    return b"".join(chunks)


async def fetch_job_page(
    url: str, transport: Optional[httpx.AsyncBaseTransport] = None
) -> FetchResult:
    """
    Fetch a job page with every protection applied.

    Parameters:
        url (str): Validated job URL.
        transport (httpx.AsyncBaseTransport | None): Injectable for tests (defaults to the guard).

    Returns:
        FetchResult: Outcome, final URL and (for ``ok``) the decoded text.
    """
    settings = get_settings()
    timeout = httpx.Timeout(settings.fetch_timeout_seconds, pool=5.0)
    headers = {
        "User-Agent": settings.fetch_user_agent,
        "Accept": "text/html,application/xhtml+xml;q=0.9,text/plain;q=0.5",
        "Accept-Language": "en;q=0.9, *;q=0.5",
    }
    current = url
    redirects: list[str] = []
    try:
        async with asyncio.timeout(settings.fetch_total_timeout_seconds):
            async with httpx.AsyncClient(
                transport=transport or GuardedTransport(),
                timeout=timeout,
                follow_redirects=False,
                trust_env=False,
                headers=headers,
            ) as client:
                for _ in range(settings.fetch_max_redirects + 1):
                    check_url_shape(current)
                    client.cookies.clear()
                    request = client.build_request("GET", current)
                    response = await client.send(request, stream=True)
                    try:
                        if response.status_code in REDIRECT_STATUSES:
                            location = response.headers.get("location")
                            if not location:
                                return FetchResult(
                                    "unreachable",
                                    current,
                                    response.status_code,
                                    reason="redirect_without_location",
                                    redirects=redirects,
                                )
                            current = urljoin(current, location)
                            redirects.append(current)
                            continue
                        return await _finish(response, current, redirects, settings.fetch_max_bytes)
                    finally:
                        await response.aclose()
                return FetchResult(
                    "unreachable", current, reason="too_many_redirects", redirects=redirects
                )
    except UrlBlockedError as exc:
        return FetchResult("forbidden_address", current, reason=exc.reason, redirects=redirects)
    except DnsResolutionError:
        return FetchResult("unreachable", current, reason="dns_failure", redirects=redirects)
    except TimeoutError:
        return FetchResult("unreachable", current, reason="timeout", redirects=redirects)
    except httpx.TimeoutException:
        return FetchResult("unreachable", current, reason="timeout", redirects=redirects)
    except httpx.HTTPError as exc:
        return FetchResult("unreachable", current, reason=type(exc).__name__, redirects=redirects)


async def _finish(
    response: httpx.Response, url: str, redirects: list[str], max_bytes: int
) -> FetchResult:
    status = response.status_code
    content_type = _content_type(response)
    if status in BLOCKED_STATUSES:
        return FetchResult(
            "blocked", url, status, content_type, reason=f"http_{status}", redirects=redirects
        )
    if status in (404, 410):
        return FetchResult(
            "not_found", url, status, content_type, reason=f"http_{status}", redirects=redirects
        )
    if status >= 400:
        return FetchResult(
            "unreachable", url, status, content_type, reason=f"http_{status}", redirects=redirects
        )
    if content_type not in ALLOWED_CONTENT_TYPES:
        return FetchResult(
            "unsupported", url, status, content_type, reason="content_type", redirects=redirects
        )
    body = await _read_limited(response, max_bytes)
    if body is None:
        return FetchResult(
            "too_large", url, status, content_type, reason="max_bytes", redirects=redirects
        )
    text = body.decode(response.encoding or "utf-8", errors="replace")
    if looks_like_challenge(text) and len(text) < 200_000:
        return FetchResult(
            "blocked", url, status, content_type, reason="bot_challenge", redirects=redirects
        )
    return FetchResult(
        "ok",
        url,
        status,
        content_type,
        text=text,
        content_hash=hashlib.sha256(body).hexdigest(),
        redirects=redirects,
    )
