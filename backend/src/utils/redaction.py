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


# 2-4 capitalised words, letters only (hyphens and apostrophes allowed), no digits,
# for example "Alex Example" or "Anna-Lena O'Neill"
_NAME_WORD = r"[^\W\d_](?:[^\W\d_]|['’.-])*"
_NAME_LINE = re.compile(rf"^{_NAME_WORD}(?:[ \t]+{_NAME_WORD}){{1,3}}$")
_HEADER_WORDS = frozenset(
    {
        "curriculum",
        "vitae",
        "resume",
        "résumé",
        "cv",
        "profile",
        "summary",
        "experience",
        "skills",
        "education",
    }
)


def strip_leading_name(text: str, max_lines: int = 3) -> str:
    """
    Replace a name line at the top of a CV with ``[name]`` (gap G-070).

    Looks at the first ``max_lines`` non-empty lines for a line that consists of
    2–4 capitalised words (no digits or punctuation besides hyphens and
    apostrophes) and isn't a section header such as "Curriculum Vitae".

    Parameters:
        text (str): CV text (contact details already redacted or not).

    Returns:
        str: The text with the first such line replaced.
    """
    lines = text.split("\n")
    seen = 0
    for index, line in enumerate(lines):
        candidate = line.strip()
        if not candidate:
            continue
        seen += 1
        words = candidate.split()
        if (
            _NAME_LINE.match(candidate)
            and all(word[0].isupper() for word in words)
            and not {word.lower().strip(".:") for word in words} & _HEADER_WORDS
            and len(candidate) <= 60
        ):
            lines[index] = "[name]"
            return "\n".join(lines)
        if seen >= max_lines:
            break
    return text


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
