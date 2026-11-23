"""
#############################################################################
### MCP quota service file
###
### @file mcp_quota_service.py
### @author WorthJob team
### @date 2026
#############################################################################

Separate MCP / public API quota (ADR-0021), metered in investigation units.

One unit per investigation created through the API or MCP (``investigations.source = 'api'``);
extension analyses are counted separately by ``plan_service``. Limits come from the plan's
``mcp`` block (``daily_units``, ``monthly_units``, ``max_concurrent``). Days and months are UTC.
"""

# Native imports
from datetime import UTC, datetime, timedelta
from typing import Optional

# Third-party imports
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.core_specs.configuration.config_loader import config_loader
from src.models.api_key_models import McpUsageResponse
from src.resources.db.orm import UserOrm
from src.resources.db.repositories.investigation_repository import InvestigationRepository
from src.services import plan_service
from src.services.api_key_service import mcp_plan_required
from src.utils.custom_logger import log_handler
from src.utils.errors import AppError

"""VARIABLES-----------------------------------------------------------"""
API_SOURCE = "api"

"""METHODS-----------------------------------------------------------"""


def _day(now: datetime) -> datetime:
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def _month(now: datetime) -> datetime:
    return _day(now).replace(day=1)


def _next_month(now: datetime) -> datetime:
    start = _month(now)
    return (start + timedelta(days=32)).replace(day=1)


async def usage(
    session: AsyncSession, user: UserOrm, now: Optional[datetime] = None
) -> McpUsageResponse:
    """
    The user's MCP usage against their plan's separate quota.

    Parameters:
        session (AsyncSession): Open session.
        user (UserOrm): The account.
        now (datetime | None): Current time (tests).

    Returns:
        McpUsageResponse: Units today and this month, running investigations, limits, resets.
    """
    now = now or datetime.now(UTC)
    repo = InvestigationRepository(session, user.id)
    limits = plan_service.mcp_limits(user)
    return McpUsageResponse(
        mcp_access=plan_service.mcp_access(user),
        units_today=await repo.count_created_since(_day(now), source=API_SOURCE),
        units_month=await repo.count_created_since(_month(now), source=API_SOURCE),
        running=await repo.count_running(API_SOURCE),
        daily_units=limits.get("daily_units"),
        monthly_units=limits.get("monthly_units"),
        max_concurrent=limits.get("max_concurrent"),
        max_api_keys=limits.get("max_api_keys"),
        resets_daily_at=_day(now) + timedelta(days=1),
        resets_monthly_at=_next_month(now),
    )


async def _alert_on_bursts(session: AsyncSession, user: UserOrm, now: datetime) -> None:
    """Log (no personal data) when an account's MCP usage in the last hour looks abusive."""
    threshold = int(config_loader["api"]["alert_units_per_hour"])
    last_hour = await InvestigationRepository(session, user.id).count_created_since(
        now - timedelta(hours=1), source=API_SOURCE
    )
    if last_hour >= threshold:
        log_handler.warning(
            "MCP usage alert: account %s started %d investigations in the last hour",
            user.id,
            last_hour,
        )


async def check_can_investigate(
    session: AsyncSession, user: UserOrm, now: Optional[datetime] = None
) -> McpUsageResponse:
    """
    Enforce the MCP quota before an API / MCP investigation is created (phases M3–M4).

    Returns:
        McpUsageResponse: Current usage (before this investigation).
    """
    if not plan_service.mcp_access(user):
        raise mcp_plan_required()
    current = await usage(session, user, now)
    await _alert_on_bursts(session, user, now or datetime.now(UTC))
    if current.daily_units is not None and current.units_today >= current.daily_units:
        raise AppError(
            429,
            "MCP_QUOTA_EXCEEDED",
            f"You've used today's {current.daily_units} MCP investigations. "
            "They reset at midnight (UTC).",
        )
    if current.monthly_units is not None and current.units_month >= current.monthly_units:
        raise AppError(
            429,
            "MCP_QUOTA_EXCEEDED",
            f"You've used this month's {current.monthly_units} MCP investigations. "
            "They reset on the 1st (UTC).",
        )
    if current.max_concurrent is not None and current.running >= current.max_concurrent:
        raise AppError(
            429,
            "MCP_CONCURRENCY_LIMIT",
            f"Up to {current.max_concurrent} MCP investigations can run at once. "
            "Wait for one to finish and try again.",
        )
    return current
