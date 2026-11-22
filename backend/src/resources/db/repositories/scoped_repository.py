"""
#############################################################################
### User-scoped repository file
###
### @file scoped_repository.py
### @author WorthJob team
### @date 2026
#############################################################################

Base class for repositories of user-owned tables. Every query is filtered by
the owner's ``user_id``, so one user can never read or change another user's
rows (PRD §17 per-user access control). Missing and foreign rows look the
same (``None``), which lets endpoints answer 404 without leaking ids.
"""

# Native imports
import uuid
from typing import Any, Optional

# Third-party imports
from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession


class UserScopedRepository[T]:
    """
    Data access for one user's rows of ``model``.

    Parameters:
        session (AsyncSession): Open database session.
        user_id (uuid.UUID): Owner; applied to every query and insert.
    """

    model: type[T]

    def __init__(self, session: AsyncSession, user_id: uuid.UUID):
        self.session = session
        self.user_id = user_id

    def _scoped(self) -> Select:
        """Base SELECT restricted to the owner."""
        return select(self.model).where(self.model.user_id == self.user_id)

    async def get(self, record_id: uuid.UUID) -> Optional[T]:
        """
        Fetch one of the owner's rows by id.

        Returns:
            The row, or None when it doesn't exist or belongs to someone else.
        """
        result = await self.session.execute(self._scoped().where(self.model.id == record_id))
        return result.scalar_one_or_none()

    async def list(self, limit: int = 50, offset: int = 0) -> list[T]:
        """List the owner's rows, newest first."""
        statement = (
            self._scoped().order_by(self.model.created_at.desc()).limit(limit).offset(offset)
        )
        return list((await self.session.execute(statement)).scalars())

    async def add(self, **values: Any) -> T:
        """Insert a row owned by the user (any ``user_id`` in ``values`` is ignored)."""
        values["user_id"] = self.user_id
        record = self.model(**values)
        self.session.add(record)
        await self.session.flush()
        return record
