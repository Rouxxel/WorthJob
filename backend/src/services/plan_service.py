"""
#############################################################################
### Plan service file
###
### @file plan_service.py
### @author WorthJob team
### @date 2026
#############################################################################

Plans and daily analysis limits (``config_file.json`` → ``plans``).

* **Free:** 5 analyses per UTC day, Trust only.
* **Plus** (€1.99/month): 25 per day, Trust + Candidate Fit + Personal Alignment.
* **Pro** (€3.99/month): unlimited, everything in Plus.
* **MCP** (€14.99/month): everything in Pro plus MCP / public API access (feature ``mcp``) with
  its own quota (``plans.mcp.mcp``, see ``mcp_quota_service``). The highest tier.

Each plan lists its ``features`` (engines) and the plan it ``upgrade_to``.

There's no payment integration yet: ``users.plan`` is set manually (admin SQL).
Deleted reports still count toward today's limit, so deleting doesn't reset it.
"""

# Native imports
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Optional

# Third-party imports
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.core_specs.configuration.config_loader import config_loader
from src.core_specs.configuration.settings import get_settings
from src.resources.db.orm import UserOrm
from src.resources.db.repositories.investigation_repository import InvestigationRepository
from src.utils.errors import AppError


@dataclass
class PlanUsage:
    """The user's plan and today's usage (returned by /users/me)."""

    id: str
    label: str
    daily_limit: Optional[int]
    used_today: int
    remaining_today: Optional[int]
    resets_at: datetime
    upgrade_available: bool
    upgrade_label: Optional[str]
    upgrade_price_eur_month: Optional[float]
    features: list[str]
    upgrade_daily_limit: Optional[int] = None
    mcp_access: bool = False
    mcp_limits: Optional[dict[str, int]] = None

    def to_dict(self) -> dict[str, Any]:
        """JSON-ready dict."""
        return asdict(self)


def plan_config(plan_id: str) -> dict[str, Any]:
    """Configuration of a plan (unknown ids fall back to the free plan)."""
    plans = config_loader["plans"]
    return plans.get(plan_id) or plans["free"]


def highest_plan_id() -> str:
    """The top tier: unlimited analyses, then the highest price (MCP)."""
    plans = config_loader["plans"]
    return max(
        plans,
        key=lambda pid: (
            plans[pid].get("daily_analyses") is None,
            plans[pid].get("price_eur_month") or 0,
        ),
    )


def effective_plan_id(user: UserOrm) -> str:
    """
    The plan that applies to the user: admins (ADMIN_EMAILS) always get the highest tier.

    Parameters:
        user: The account.

    Returns:
        A plan id from config_file.json → plans.
    """
    if user.is_admin or user.email in get_settings().admin_emails_list:
        return highest_plan_id()
    return user.plan if user.plan in config_loader["plans"] else "free"


def _start_of_day(now: datetime) -> datetime:
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


async def usage(session: AsyncSession, user: UserOrm, now: Optional[datetime] = None) -> PlanUsage:
    """
    Today's usage for the user's plan.

    Parameters:
        session (AsyncSession): Open session.
        user (UserOrm): The account.
        now (datetime | None): Current time (tests).

    Returns:
        PlanUsage: Plan, limit, used and remaining analyses, reset time, upgrade offer.
    """
    now = now or datetime.now(UTC)
    plan_id = effective_plan_id(user)
    cfg = plan_config(plan_id)
    limit = cfg.get("daily_analyses")
    used = await InvestigationRepository(session, user.id).count_created_since(_start_of_day(now))
    upgrade = config_loader["plans"].get(cfg.get("upgrade_to") or "")
    return PlanUsage(
        id=plan_id,
        label=cfg["label"],
        daily_limit=limit,
        used_today=used,
        remaining_today=None if limit is None else max(0, limit - used),
        resets_at=_start_of_day(now) + timedelta(days=1),
        upgrade_available=upgrade is not None,
        upgrade_label=upgrade["label"] if upgrade else None,
        upgrade_price_eur_month=upgrade.get("price_eur_month") if upgrade else None,
        features=list(cfg.get("features") or ["trust"]),
        upgrade_daily_limit=upgrade.get("daily_analyses") if upgrade else None,
        mcp_access="mcp" in (cfg.get("features") or []),
        mcp_limits=dict(cfg["mcp"]) if "mcp" in (cfg.get("features") or []) else None,
    )


async def check_can_analyze(session: AsyncSession, user: UserOrm) -> None:
    """
    Enforce the plan's daily limit before starting an analysis.

    Raises:
        AppError: 429 ``ANALYZE_QUOTA_EXCEEDED`` when today's analyses are used up.
    """
    current = await usage(session, user)
    if current.remaining_today is not None and current.remaining_today <= 0:
        offer = ""
        if current.upgrade_available:
            more = (
                "unlimited analyses"
                if current.upgrade_daily_limit is None
                else f"{current.upgrade_daily_limit} analyses a day"
            )
            offer = (
                f" {more.capitalize()} with WorthJob {current.upgrade_label} "
                f"(€{current.upgrade_price_eur_month:.2f}/month) are coming soon."
            )
        raise AppError(
            429,
            "ANALYZE_QUOTA_EXCEEDED",
            f"You've used today's {current.daily_limit} analyses on the {current.label} plan. "
            f"They reset at midnight (UTC).{offer}",
        )


def features_for(user: UserOrm) -> list[str]:
    """Engines included in the user's plan (stored on each investigation at creation)."""
    plan_id = effective_plan_id(user)
    return list(plan_config(plan_id).get("features") or ["trust"])


def mcp_access(user: UserOrm) -> bool:
    """True when the user's effective plan includes MCP / public API access (feature ``mcp``)."""
    return "mcp" in features_for(user)


def mcp_limits(user: UserOrm) -> dict[str, int]:
    """MCP quota of the user's effective plan (``plans.<id>.mcp``); empty without MCP access."""
    return dict(plan_config(effective_plan_id(user)).get("mcp") or {})
