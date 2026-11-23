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
    LargeBinary,
    String,
    Text,
    false,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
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
        CheckConstraint("plan IN ('free', 'plus', 'pro', 'mcp')", name="plan"),
    )

    email: Mapped[str] = mapped_column(String(254), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    is_test_account: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    # Subscription plan: free, plus, pro or mcp (config_file.json "plans"); set manually for now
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


class ApiKeyOrm(IdMixin, TimestampMixin, Base):
    """
    API key for the public API and MCP server (ADR-0020). Only an HMAC of the secret is stored;
    ``prefix`` (for example ``wj_live_Ab3x``) identifies the key in the UI.
    """

    __tablename__ = "api_keys"
    __table_args__ = (
        Index("uq_api_keys_key_hash", "key_hash", unique=True),
        Index("ix_api_keys_user_id", "user_id"),
    )

    user_id: Mapped[uuid.UUID] = _user_fk()
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    key_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    scopes: Mapped[list[str]] = mapped_column(ARRAY(String(40)), nullable=False)
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class OAuthClientOrm(IdMixin, TimestampMixin, Base):
    """
    OAuth 2.1 public client (an MCP host), registered dynamically (RFC 7591) or by an admin.
    ``id`` is the ``client_id``. Built-in authorization server, ADR-0026.
    """

    __tablename__ = "oauth_clients"

    client_name: Mapped[str] = mapped_column(String(120), nullable=False)
    redirect_uris: Mapped[list[str]] = mapped_column(ARRAY(String(2048)), nullable=False)


class OAuthCodeOrm(IdMixin, TimestampMixin, Base):
    """Single-use authorization code (PKCE S256), stored as an HMAC, valid for minutes."""

    __tablename__ = "oauth_codes"
    __table_args__ = (Index("uq_oauth_codes_code_hash", "code_hash", unique=True),)

    client_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("oauth_clients.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = _user_fk()
    code_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    redirect_uri: Mapped[str] = mapped_column(String(2048), nullable=False)
    code_challenge: Mapped[str] = mapped_column(String(128), nullable=False)
    scopes: Mapped[list[str]] = mapped_column(ARRAY(String(40)), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class OAuthTokenOrm(IdMixin, TimestampMixin, Base):
    """Access + refresh token pair (both stored as HMACs). Refresh tokens rotate on use."""

    __tablename__ = "oauth_tokens"
    __table_args__ = (
        Index("uq_oauth_tokens_access_hash", "access_hash", unique=True),
        Index("uq_oauth_tokens_refresh_hash", "refresh_hash", unique=True),
        Index("ix_oauth_tokens_user_id", "user_id"),
    )

    client_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("oauth_clients.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = _user_fk()
    access_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    refresh_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    scopes: Mapped[list[str]] = mapped_column(ARRAY(String(40)), nullable=False)
    access_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    refresh_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
