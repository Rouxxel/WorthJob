"""
#############################################################################
### Analytics ORM file
###
### @file analytics_orm.py
### @author WorthJob team
### @date 2026
#############################################################################

Product analytics events (PRD §18). ``properties`` must never contain
personal data; event names are validated against an allowlist in
``analytics_service``.
"""

# Native imports
import uuid
from datetime import datetime
from typing import Any, Optional

# Third-party imports
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, false, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

# Other files imports
from src.resources.db.base import Base
from src.resources.db.orm.mixins import IdMixin


class AnalyticsEventOrm(IdMixin, Base):
    """One analytics event (append-only)."""

    __tablename__ = "analytics_events"
    __table_args__ = (
        Index("ix_analytics_events_event_name_occurred_at", "event_name", "occurred_at"),
        Index("ix_analytics_events_user_id", "user_id"),
    )

    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    anonymous_install_id: Mapped[Optional[str]] = mapped_column(String(64))
    event_name: Mapped[str] = mapped_column(String(50), nullable=False)
    properties: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    is_test: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
