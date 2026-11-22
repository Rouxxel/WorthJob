"""
#############################################################################
### Job URL normalization file
###
### @file url_normalization.py
### @author WorthJob team
### @date 2026
#############################################################################

Format checks and normalization for job advertisement URLs (plan §4.5).

``normalize_job_url`` produces the ``jobs.normalized_url`` key, so the same
advertisement shared with different tracking parameters maps to one job:

* only ``http``/``https``; no user-info (``user:pass@``); a host is required
* scheme and host lower-cased; default ports and fragments removed
* tracking parameters (``utm_*``, ``gclid``, ``fbclid``, ...) dropped, the
  remaining query parameters sorted

This is a *format* check only. Network safety (DNS resolution, private IP
blocking, redirect validation) is enforced by the SSRF guard in Phase 3
before anything is fetched.
"""

# Native imports
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# Other files imports
from src.core_specs.configuration.config_loader import config_loader
from src.utils.errors import AppError

"""VARIABLES-----------------------------------------------------------"""
TRACKING_PARAMS = frozenset(
    {
        "gclid",
        "fbclid",
        "msclkid",
        "mc_cid",
        "mc_eid",
        "igshid",
        "ref",
        "refid",
        "trk",
        "trackingid",
    }
)
_DEFAULT_PORTS = {"http": 80, "https": 443}


@dataclass(frozen=True)
class NormalizedJobUrl:
    """A validated job URL."""

    source_url: str
    normalized_url: str
    domain: str


def _invalid(message: str) -> AppError:
    return AppError(400, "URL_INVALID", message)


def normalize_job_url(raw_url: str) -> NormalizedJobUrl:
    """
    Validate and normalize a job advertisement URL.

    Parameters:
        raw_url (str): URL as pasted by the user.

    Returns:
        NormalizedJobUrl: Original URL, normalized key and domain.

    Raises:
        AppError: 400 ``URL_INVALID`` with a user-facing reason.
    """
    url = (raw_url or "").strip()
    if not url:
        raise _invalid("Please paste the job advertisement URL.")
    if len(url) > config_loader["investigations"]["url_max_length"]:
        raise _invalid("This URL is too long.")
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        raise _invalid("This doesn't look like a valid web address.") from None

    scheme = parts.scheme.lower()
    if scheme not in _DEFAULT_PORTS:
        raise _invalid("Only http:// and https:// job links are supported.")
    if parts.username is not None or parts.password is not None:
        raise _invalid("Links containing a username or password are not supported.")
    host = (parts.hostname or "").rstrip(".").lower()
    # Hostnames need a dot; IP literals (including IPv6) and localhost pass here so the
    # SSRF guard can reject them with the clearer URL_BLOCKED error
    if not host or ("." not in host and ":" not in host and host != "localhost"):
        raise _invalid("This doesn't look like a valid web address.")

    netloc = host if port in (None, _DEFAULT_PORTS[scheme]) else f"{host}:{port}"
    query = urlencode(
        sorted(
            (key, value)
            for key, value in parse_qsl(parts.query, keep_blank_values=True)
            if not key.lower().startswith("utm_") and key.lower() not in TRACKING_PARAMS
        )
    )
    normalized = urlunsplit((scheme, netloc, parts.path or "/", query, ""))
    return NormalizedJobUrl(source_url=url, normalized_url=normalized, domain=host)
