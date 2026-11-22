"""
#############################################################################
### User repositories file
###
### @file user_repository.py
### @author WorthJob team
### @date 2026
#############################################################################

Data access for accounts and the user-owned profile tables.
"""

# Native imports
import uuid
from typing import Optional

# Third-party imports
from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

# Other files imports
from src.resources.db.orm import CvDocumentOrm, UserOrm, UserPreferencesOrm, UserProfileOrm
from src.resources.db.repositories.scoped_repository import UserScopedRepository


class UserRepository:
    """Accounts. Soft-deleted users are invisible to every lookup."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_email(self, email: str) -> Optional[UserOrm]:
        """Find an active user by normalized (lower-case) email."""
        statement = select(UserOrm).where(UserOrm.email == email, UserOrm.deleted_at.is_(None))
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def get_by_id(self, user_id: uuid.UUID) -> Optional[UserOrm]:
        """Find an active user by id."""
        statement = select(UserOrm).where(UserOrm.id == user_id, UserOrm.deleted_at.is_(None))
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def create(
        self, email: str, password_hash: str, is_admin: bool, is_test_account: bool
    ) -> UserOrm:
        """Insert a new user (flushes to obtain the id; the caller commits)."""
        user = UserOrm(
            email=email,
            password_hash=password_hash,
            is_admin=is_admin,
            is_test_account=is_test_account,
        )
        self.session.add(user)
        await self.session.flush()
        return user


class ProfileRepository(UserScopedRepository[UserProfileOrm]):
    """The user's basic profile (one row per user)."""

    model = UserProfileOrm

    async def get_own(self) -> Optional[UserProfileOrm]:
        """Return the user's profile row, if any."""
        return (await self.session.execute(self._scoped())).scalar_one_or_none()


class OnboardingRepository:
    """Read-only onboarding indicators for one user."""

    def __init__(self, session: AsyncSession, user_id: uuid.UUID):
        self.session = session
        self.user_id = user_id

    async def has_active_cv(self) -> bool:
        """True when the user has an active CV document."""
        statement = select(
            exists().where(CvDocumentOrm.user_id == self.user_id, CvDocumentOrm.is_active.is_(True))
        )
        return bool((await self.session.execute(statement)).scalar())

    async def preferences_completed(self) -> bool:
        """True when the questionnaire's core sections were completed."""
        statement = select(
            exists().where(
                UserPreferencesOrm.user_id == self.user_id,
                UserPreferencesOrm.completed_at.is_not(None),
            )
        )
        return bool((await self.session.execute(statement)).scalar())
