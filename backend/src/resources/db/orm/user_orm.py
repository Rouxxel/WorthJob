"""
#############################################################################
### User and profile ORM file
###
### @file user_orm.py
### @author WorthJob team
### @date 2026
#############################################################################

Accounts and persistent career context (PRD §5.2, plan §4.1):
``users``, ``user_profiles``, ``cv_documents``, ``candidate_profiles``,
``user_preferences``. All user-owned rows cascade on account deletion.
"""

# Native imports
import uuid
from datetime import datetime
from typing import Any, Optional

# Third-party imports
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    false,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

# Other files imports
from src.resources.db.base import Base
from src.resources.db.orm.mixins import IdMixin, TimestampMixin, check_in

"""VARIABLES-----------------------------------------------------------"""
CV_STATUSES = ("uploaded", "parsed", "failed")


def _user_fk() -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )


class UserOrm(IdMixin, TimestampMixin, Base):
    """WorthJob account. ``email`` is stored normalized to lower case."""

    __tablename__ = "users"
    __table_args__ = (
        Index("uq_users_email", "email", unique=True),
        CheckConstraint("plan IN ('free', 'plus')", name="plan"),
    )

    email: Mapped[str] = mapped_column(String(254), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    is_test_account: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    # Subscription plan: free (daily limit) or plus (unlimited). Set manually until payments exist.
    plan: Mapped[str] = mapped_column(String(10), nullable=False, server_default="free")
    failed_login_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    locked_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class UserProfileOrm(IdMixin, TimestampMixin, Base):
    """Basic profile and career goals (1:1 with users)."""

    __tablename__ = "user_profiles"
    __table_args__ = (Index("uq_user_profiles_user_id", "user_id", unique=True),)

    user_id: Mapped[uuid.UUID] = _user_fk()
    display_name: Mapped[Optional[str]] = mapped_column(String(120))
    career_goals: Mapped[Optional[str]] = mapped_column(Text)
    current_priorities: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    profile_updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class CvDocumentOrm(IdMixin, TimestampMixin, Base):
    """Metadata of an uploaded CV; the file itself lives in private storage (ADR-008)."""

    __tablename__ = "cv_documents"
    __table_args__ = (
        CheckConstraint(check_in("status", CV_STATUSES), name="status"),
        Index("ix_cv_documents_user_id", "user_id"),
    )

    user_id: Mapped[uuid.UUID] = _user_fk()
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="uploaded")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    # User-facing reason when parsing failed (for example "no readable text"); never internals
    parse_error: Mapped[Optional[str]] = mapped_column(String(300))


class CandidateProfileOrm(IdMixin, TimestampMixin, Base):
    """Structured candidate profile extracted from a CV and reviewed by the user."""

    __tablename__ = "candidate_profiles"
    __table_args__ = (Index("ix_candidate_profiles_user_id", "user_id"),)

    user_id: Mapped[uuid.UUID] = _user_fk()
    cv_document_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cv_documents.id", ondelete="SET NULL")
    )
    data: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    user_reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))


class UserPreferencesOrm(IdMixin, TimestampMixin, Base):
    """Career preferences questionnaire answers (1:1 with users, JSONB)."""

    __tablename__ = "user_preferences"
    __table_args__ = (Index("uq_user_preferences_user_id", "user_id", unique=True),)

    user_id: Mapped[uuid.UUID] = _user_fk()
    data: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
