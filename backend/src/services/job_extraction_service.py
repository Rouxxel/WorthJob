"""
#############################################################################
### Job extraction service file
###
### @file job_extraction_service.py
### @author WorthJob team
### @date 2026
#############################################################################

Deterministic extraction of job details from a fetched page or pasted text
(PRD §14 step 4, plan Phase 3). Order of preference:

1. **JSON-LD ``JobPosting``** (schema.org): title, hiring organization,
   ``datePosted``, ``validThrough``, employment type, location, remote flag,
   salary. These are also key ghost-job and transparency signals.
2. **Meta / OpenGraph tags** and the ``<title>``.
3. **Readable main text**: scripts, styles, navigation, headers, footers,
   forms and hidden elements are dropped; whitespace is collapsed and the text
   capped at ``MAX_TEXT_CHARS``.

Gemini normalization is added on top in Phase 4. Uses only the standard
library parser (no HTML is ever executed or rendered).
"""

# Native imports
import json
import re
from dataclasses import asdict, dataclass, field
from html import unescape
from html.parser import HTMLParser
from typing import Any, Optional

"""VARIABLES-----------------------------------------------------------"""
MAX_TEXT_CHARS = 30_000
MIN_USEFUL_TEXT_CHARS = 200
SKIP_TAGS = frozenset(
    {
        "script",
        "style",
        "noscript",
        "template",
        "svg",
        "nav",
        "header",
        "footer",
        "form",
        "iframe",
        "button",
        "select",
    }
)
BLOCK_TAGS = frozenset(
    {
        "p",
        "div",
        "li",
        "br",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "section",
        "article",
        "tr",
        "ul",
        "ol",
        "table",
    }
)
_WS = re.compile(r"[ \t\r\f\v]+")
_NL = re.compile(r"\n\s*\n+")


@dataclass
class ExtractedJob:
    """Job details extracted for one investigation (stored as JSONB)."""

    source: str
    title: Optional[str] = None
    company: Optional[str] = None
    company_url: Optional[str] = None
    location: Optional[str] = None
    employment_type: Optional[str] = None
    work_mode: Optional[str] = None
    salary: Optional[dict[str, Any]] = None
    date_posted: Optional[str] = None
    valid_through: Optional[str] = None
    description_text: str = ""
    page_title: Optional[str] = None
    meta_description: Optional[str] = None
    has_json_ld: bool = False
    text_length: int = 0
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """JSON-serializable dict."""
        return asdict(self)

    @property
    def has_enough_text(self) -> bool:
        """Enough content to analyse (otherwise ask the user to paste the description)."""
        return self.text_length >= MIN_USEFUL_TEXT_CHARS


class _PageParser(HTMLParser):
    """Collects JSON-LD blocks, meta tags, the title and visible text."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.json_ld: list[str] = []
        self.meta: dict[str, str] = {}
        self.title = ""
        self._text: list[str] = []
        self._skip_depth = 0
        self._in_json_ld = False
        self._in_title = False
        self._buffer: list[str] = []

    def handle_starttag(self, tag, attrs):
        attributes = {name.lower(): (value or "") for name, value in attrs}
        if tag == "script" and attributes.get("type", "").lower() == "application/ld+json":
            self._in_json_ld = True
            self._buffer = []
            return
        if tag == "meta":
            key = (attributes.get("property") or attributes.get("name") or "").lower()
            if key and attributes.get("content"):
                self.meta.setdefault(key, attributes["content"].strip())
            return
        if tag == "title":
            self._in_title = True
        hidden = "hidden" in attributes or attributes.get("aria-hidden") == "true"
        if tag in SKIP_TAGS or hidden:
            self._skip_depth += 1
        elif tag in BLOCK_TAGS:
            self._text.append("\n")

    def handle_endtag(self, tag):
        if tag == "script" and self._in_json_ld:
            self.json_ld.append("".join(self._buffer))
            self._in_json_ld = False
            return
        if tag == "title":
            self._in_title = False
        if (tag in SKIP_TAGS) and self._skip_depth > 0:
            self._skip_depth -= 1
        elif tag in BLOCK_TAGS:
            self._text.append("\n")

    def handle_data(self, data):
        if self._in_json_ld:
            self._buffer.append(data)
        elif self._in_title:
            self.title += data
        elif self._skip_depth == 0:
            self._text.append(data)

    @property
    def text(self) -> str:
        return clean_text("".join(self._text))


def clean_text(text: str) -> str:
    """
    Collapse whitespace, keep paragraph breaks, drop repeated lines, cap the length.

    Repeated lines are page clutter (menus, cookie banners, "related jobs" headers, footers
    captured with the ad). Keeping only their first occurrence saves LLM tokens without
    losing ad content; one-word bullet points such as "Python" stay unless repeated.
    """
    seen: set[str] = set()
    lines = []
    for raw in unescape(text).split("\n"):
        line = _WS.sub(" ", raw).strip()
        key = line.lower()
        if line and key in seen:
            continue
        if line:
            seen.add(key)
        lines.append(line)
    return _NL.sub("\n\n", "\n".join(lines)).strip()[:MAX_TEXT_CHARS]


def _html_to_text(fragment: str) -> str:
    parser = _PageParser()
    parser.feed(fragment)
    parser.close()
    return parser.text


def _iter_nodes(value: Any):
    if isinstance(value, list):
        for item in value:
            yield from _iter_nodes(item)
    elif isinstance(value, dict):
        yield value
        if "@graph" in value:
            yield from _iter_nodes(value["@graph"])


def _is_job_posting(node: dict) -> bool:
    types = node.get("@type")
    types = types if isinstance(types, list) else [types]
    return any(str(t).lower() == "jobposting" for t in types)


def find_job_posting(blocks: list[str]) -> Optional[dict[str, Any]]:
    """Return the first schema.org JobPosting found in JSON-LD blocks (invalid JSON is skipped)."""
    for block in blocks:
        try:
            data = json.loads(block.strip())
        except (json.JSONDecodeError, ValueError):
            continue
        for node in _iter_nodes(data):
            if _is_job_posting(node):
                return node
    return None


def _text(value: Any) -> Optional[str]:
    if isinstance(value, dict):
        value = value.get("name") or value.get("@value")
    if isinstance(value, list):
        value = ", ".join(str(v) for v in value if v)
    if value is None:
        return None
    text = clean_text(str(value))
    return text[:300] or None


def _location(posting: dict) -> Optional[str]:
    locations = posting.get("jobLocation")
    locations = locations if isinstance(locations, list) else [locations]
    parts = []
    for location in locations:
        if not isinstance(location, dict):
            continue
        address = location.get("address")
        if isinstance(address, dict):
            bits = [
                address.get("addressLocality"),
                address.get("addressRegion"),
                _text(address.get("addressCountry")),
            ]
            parts.append(", ".join(str(b) for b in bits if b))
        elif address:
            parts.append(str(address))
    joined = "; ".join(p for p in parts if p)
    return joined[:300] or None


def _salary(posting: dict) -> Optional[dict[str, Any]]:
    salary = posting.get("baseSalary") or posting.get("estimatedSalary")
    if isinstance(salary, list):
        salary = salary[0] if salary else None
    if not isinstance(salary, dict):
        return None
    value = salary.get("value")
    result: dict[str, Any] = {"currency": salary.get("currency")}
    if isinstance(value, dict):
        result.update(
            {
                "min": value.get("minValue"),
                "max": value.get("maxValue"),
                "value": value.get("value"),
                "unit": value.get("unitText"),
            }
        )
    else:
        result["value"] = value
    result = {k: v for k, v in result.items() if v not in (None, "")}
    return result if len(result) > (1 if "currency" in result else 0) else None


def _company_url(posting: dict) -> Optional[str]:
    organization = posting.get("hiringOrganization")
    url = organization.get("sameAs") if isinstance(organization, dict) else None
    if isinstance(url, list):
        url = url[0] if url else None
    return str(url)[:500] if url and str(url).startswith(("http://", "https://")) else None


def _employment_type(posting: dict) -> Optional[str]:
    value = posting.get("employmentType")
    if isinstance(value, list):
        value = ", ".join(str(v) for v in value)
    return str(value).lower().replace("_", " ")[:50] if value else None


def _work_mode(posting: dict, text: str) -> Optional[str]:
    if str(posting.get("jobLocationType", "")).upper() == "TELECOMMUTE":
        return "remote"
    lowered = text[:5000].lower()
    if "hybrid" in lowered:
        return "hybrid"
    return None


def extract_from_html(html: str) -> ExtractedJob:
    """
    Extract job details from a fetched HTML page.

    Parameters:
        html (str): Page source (untrusted; never executed).

    Returns:
        ExtractedJob: Structured fields plus readable text.
    """
    parser = _PageParser()
    try:
        parser.feed(html)
        parser.close()
    except Exception:  # noqa: S110  # pylint: disable=broad-exception-caught
        pass  # HTMLParser is lenient; partial results are still useful
    posting = find_job_posting(parser.json_ld) or {}
    page_text = parser.text
    description = (
        _html_to_text(str(posting.get("description", ""))) if posting.get("description") else ""
    )
    body = description if len(description) >= MIN_USEFUL_TEXT_CHARS else page_text
    meta = parser.meta
    job = ExtractedJob(
        source="fetched",
        title=_text(posting.get("title")) or _text(meta.get("og:title")) or _text(parser.title),
        company=_text(posting.get("hiringOrganization")) or _text(meta.get("og:site_name")),
        company_url=_company_url(posting),
        location=_location(posting) if posting else None,
        employment_type=_employment_type(posting),
        work_mode=_work_mode(posting, body),
        salary=_salary(posting),
        date_posted=_text(posting.get("datePosted")),
        valid_through=_text(posting.get("validThrough")),
        description_text=body,
        page_title=_text(parser.title),
        meta_description=_text(meta.get("og:description") or meta.get("description")),
        has_json_ld=bool(posting),
        text_length=len(body),
    )
    if not posting:
        job.warnings.append("no_structured_job_data")
    if not job.has_enough_text:
        job.warnings.append("too_little_text")
    return job


def extract_from_text(text: str) -> ExtractedJob:
    """
    Build an extraction from a pasted job description (manual fallback).

    Parameters:
        text (str): Pasted description.

    Returns:
        ExtractedJob: Readable text with a best-effort title (first non-empty line).
    """
    body = clean_text(text)
    first_line = next((line.strip() for line in body.split("\n") if line.strip()), "")
    job = ExtractedJob(
        source="manual",
        title=first_line if 0 < len(first_line) <= 120 else None,
        description_text=body,
        work_mode=_work_mode({}, body),
        text_length=len(body),
    )
    if not job.has_enough_text:
        job.warnings.append("too_little_text")
    return job
