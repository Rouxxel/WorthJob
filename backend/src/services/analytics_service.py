"""
#############################################################################
### Analytics service file
###
### @file analytics_service.py
### @author WorthJob team
### @date 2026
#############################################################################

Records product analytics events (PRD §18).

* Only allowlisted event names are stored.
* ``properties`` must be free of personal data (no emails, names, URLs with
  personal paths, CV content); keys and values are limited in size.
* Tracking never raises into the request path: it uses its own session and
  logs failures as warnings.
"""

# Native imports
import uuid
from typing import Any, Optional

# Other files imports
from src.resources.db.engine import get_sessionmaker
from src.resources.db.orm import AnalyticsEventOrm
from src.utils.custom_logger import log_handler
from src.utils.redaction import redact_contact_details

"""VARIABLES-----------------------------------------------------------"""
EVENT_NAMES = frozenset(
    {
        "account_created",
        "extension_installed",
        "cv_uploaded",
        "preferences_completed",
        "job_scan_started",
        "job_scan_completed",
        "report_viewed",
        "report_shared",
        "feedback_submitted",
        "api_investigation_reused",
    }
)
CLIENT_EVENT_NAMES = frozenset({"extension_installed", "report_viewed", "report_shared"})
PERSONAL_KEYS = frozenset(
    {"email", "name", "phone", "address", "user", "username", "cv", "text", "url"}
)
_MAX_PROPERTIES = 20
_MAX_VALUE_LENGTH = 200


def _clean_properties(properties: Optional[dict[str, Any]]) -> dict[str, Any]:
    """Keep only small scalar values under short, non-personal keys; scrub contact details."""
    cleaned: dict[str, Any] = {}
    for key, value in list((properties or {}).items())[:_MAX_PROPERTIES]:
        if not isinstance(key, str) or len(key) > 50 or key.lower() in PERSONAL_KEYS:
            continue
        if isinstance(value, str):
            cleaned[key] = redact_contact_details(value[:_MAX_VALUE_LENGTH])
        elif isinstance(value, (bool, int, float)) or value is None:
            cleaned[key] = value
    return cleaned


async def track(
    event_name: str,
    *,
    user_id: Optional[uuid.UUID] = None,
    is_test: bool = False,
    anonymous_install_id: Optional[str] = None,
    properties: Optional[dict[str, Any]] = None,
) -> bool:
    """
    Store an analytics event.

    Parameters:
        event_name (str): One of ``EVENT_NAMES``.
        user_id (uuid.UUID | None): Acting user, if known.
        is_test (bool): Event comes from a test account (excluded from metrics).
        anonymous_install_id (str | None): Random install id (extension events).
        properties (dict | None): Small, non-personal properties.

    Returns:
        bool: True when stored; False when rejected or on any error (never raises).
    """
    if event_name not in EVENT_NAMES:
        log_handler.warning("Rejected unknown analytics event %r", event_name[:50])
        return False
    sessionmaker = get_sessionmaker()
    if sessionmaker is None:
        return False
    try:
        async with sessionmaker() as session:
            session.add(
                AnalyticsEventOrm(
                    event_name=event_name,
                    user_id=user_id,
                    is_test=is_test,
                    anonymous_install_id=anonymous_install_id,
                    properties=_clean_properties(properties),
                )
            )
            await session.commit()
        return True
    except Exception as exc:  # pylint: disable=broad-exception-caught
        log_handler.warning("Analytics event %s not stored: %s", event_name, type(exc).__name__)
        return False
