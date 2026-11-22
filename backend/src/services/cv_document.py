"""
#############################################################################
### CV document file
###
### @file cv_document.py
### @author WorthJob team
### @date 2026
#############################################################################

Validation and text extraction for uploaded CVs (PRD §12, plan §4.5).

Upload checks (``validate_cv``), all before anything is stored:

* ``.pdf`` file name and ``application/pdf`` content type
* PDF magic bytes ``%PDF-``
* size ≤ ``CV_MAX_SIZE_MB``
* parseable by ``pypdf``, not encrypted, and ≤ ``CV_MAX_PAGES`` pages

Text extraction (``extract_text``) is bounded by the page cap and
``MAX_CV_TEXT_CHARS`` and runs in a worker thread. Scanned or image-only PDFs
give a clear error (no OCR in the MVP).
"""

# Native imports
import hashlib
import io
from dataclasses import dataclass

# Third-party imports
from pypdf import PdfReader
from pypdf.errors import PdfReadError

# Other files imports
from src.core_specs.configuration.settings import get_settings
from src.utils.errors import AppError

"""VARIABLES-----------------------------------------------------------"""
MAX_CV_TEXT_CHARS = 40_000
MIN_CV_TEXT_CHARS = 200
PDF_MAGIC = b"%PDF-"


@dataclass(frozen=True)
class ValidatedCv:
    """A CV that passed every upload check."""

    data: bytes
    filename: str
    size_bytes: int
    sha256: str
    pages: int


def _reject(code: str, message: str) -> AppError:
    return AppError(400, code, message)


def _safe_filename(filename: str) -> str:
    name = (filename or "cv.pdf").replace("\\", "/").rsplit("/", 1)[-1]
    cleaned = "".join(ch for ch in name if ch.isprintable() and ch not in '<>:"|?*')[:255]
    return cleaned or "cv.pdf"


def validate_cv(data: bytes, filename: str, content_type: str) -> ValidatedCv:
    """
    Validate an uploaded CV.

    Parameters:
        data (bytes): File content.
        filename (str): Original file name (only used for display).
        content_type (str): Declared MIME type.

    Returns:
        ValidatedCv: The accepted file with its hash and page count.

    Raises:
        AppError: 400 ``CV_INVALID_TYPE`` / ``CV_TOO_LARGE`` / ``CV_EMPTY`` /
            ``CV_ENCRYPTED`` / ``CV_TOO_MANY_PAGES`` / ``CV_UNREADABLE``.
    """
    settings = get_settings()
    max_bytes = settings.cv_max_size_mb * 1024 * 1024
    if not data:
        raise _reject("CV_EMPTY", "The uploaded file is empty.")
    if len(data) > max_bytes:
        raise _reject("CV_TOO_LARGE", f"The CV must be at most {settings.cv_max_size_mb} MB.")
    name = _safe_filename(filename)
    declared = (content_type or "").split(";", 1)[0].strip().lower()
    if (
        not name.lower().endswith(".pdf")
        or declared != "application/pdf"
        or not data.startswith(PDF_MAGIC)
    ):
        raise _reject("CV_INVALID_TYPE", "Please upload your CV as a PDF file.")
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        encrypted = reader.is_encrypted
        pages = 0 if encrypted else len(reader.pages)
    except (PdfReadError, ValueError, OSError, KeyError, TypeError):
        raise _reject(
            "CV_UNREADABLE", "This PDF couldn't be opened. Please export it again and retry."
        ) from None
    if encrypted:
        raise _reject(
            "CV_ENCRYPTED", "This PDF is password-protected. Please upload an unprotected copy."
        )
    if pages == 0:
        raise _reject("CV_UNREADABLE", "This PDF has no pages.")
    if pages > settings.cv_max_pages:
        raise _reject(
            "CV_TOO_MANY_PAGES", f"The CV can have at most {settings.cv_max_pages} pages."
        )
    return ValidatedCv(data, name, len(data), hashlib.sha256(data).hexdigest(), pages)


def extract_text(data: bytes) -> str:
    """
    Extract plain text from a validated PDF (page and character caps applied).

    Parameters:
        data (bytes): PDF content.

    Returns:
        str: Extracted text (may be empty for scanned PDFs).
    """
    reader = PdfReader(io.BytesIO(data), strict=False)
    chunks: list[str] = []
    total = 0
    for page in reader.pages[: get_settings().cv_max_pages]:
        try:
            text = page.extract_text() or ""
        except Exception:  # noqa: BLE001 - malformed page content; skip it  # pylint: disable=broad-exception-caught
            text = ""
        chunks.append(text)
        total += len(text)
        if total >= MAX_CV_TEXT_CHARS:
            break
    return "\n".join(chunks)[:MAX_CV_TEXT_CHARS].strip()
