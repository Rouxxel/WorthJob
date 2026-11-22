"""
#############################################################################
### Redaction file
###
### @file redaction.py
### @author WorthJob team
### @date 2026
#############################################################################

Removes contact details from text before it leaves the backend (plan §4.5
data minimization) and from log records.

* ``redact_contact_details``: email addresses, phone numbers, URLs (LinkedIn,
  GitHub, personal sites) and street-address-like lines become placeholders
  (``[email]``, ``[phone]``, ``[link]``, ``[address]``).
* ``RedactingFilter``: a ``logging.Filter`` that applies the same rules to every
  log message, as defence in depth (code should never log such data at all).
"""

# Native imports
import logging
import re

"""VARIABLES-----------------------------------------------------------"""
_EMAIL = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
_URL = re.compile(
    r"\b(?:https?://|www\.)\S+|\b(?:linkedin\.com|github\.com|xing\.com)/\S+",
    re.IGNORECASE,
)
# International or national phone numbers: at least 7 digits, allowing separators and +, ( )
_PHONE = re.compile(r"(?<![\w/])(?:\+|00)?\(?\d[\d\s().-]{6,}\d(?![\w/])")
_STREET_WORDS = (
    r"(?:street|st\.|road|rd\.|avenue|ave\.|lane|stra(?:ß|ss)e|str\.|weg|platz|allee|gasse)"
)
_ADDRESS = re.compile(
    # "12 Baker Street" style, or "Musterstraße 12" / "Hauptstr. 5" style (compound street names)
    r"^.*\b\d{1,5}\w?\s+[^\W\d_][\w.\- ]{0,40}\s" + _STREET_WORDS + r"\b.*$"
    r"|^.*\w*" + _STREET_WORDS + r"\s*\d{1,5}\w?\b.*$",
    re.IGNORECASE | re.MULTILINE,
)
_DATE_LIKE = re.compile(r"^\d{4}\s*[-–]\s*\d{2,4}$|^\d{1,2}[./]\d{4}\s*[-–]")


def _phone(match: re.Match) -> str:
    text = match.group(0)
    digits = re.sub(r"\D", "", text)
    # Keep year ranges and similar ("2019 - 2023", "01/2020 - 12/2022") untouched
    if _DATE_LIKE.match(text.strip()) or len(digits) < 7 or len(digits) > 15:
        return text
    return "[phone]"


def redact_contact_details(text: str) -> str:
    """
    Replace contact details with placeholders.

    Parameters:
        text (str): CV or other personal text.

    Returns:
        str: Text without emails, phone numbers, URLs or address lines.
    """
    if not text:
        return text
    text = _EMAIL.sub("[email]", text)
    text = _URL.sub("[link]", text)
    text = _ADDRESS.sub("[address]", text)
    return _PHONE.sub(_phone, text)


class RedactingFilter(logging.Filter):
    """Redacts emails and phone numbers from log messages."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # pylint: disable=broad-exception-caught
            return True
        redacted = _PHONE.sub(_phone, _EMAIL.sub("[email]", message))
        if redacted != message:
            record.msg, record.args = redacted, None
        return True
