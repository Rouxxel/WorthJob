"""plan_pro

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-22 15:54:13.300781

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0010'
down_revision: Union[str, Sequence[str], None] = '0009'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema.

    Rules (migrations/README.md): tables live in the WorthJob schema, and every
    new table must run ``ALTER TABLE ... ENABLE ROW LEVEL SECURITY`` (ADR-015).
    After editing, export SQL with scripts/export_sql_migrations.
    """
    # Third tier: Pro (unlimited)
    op.drop_constraint(op.f("ck_users_plan"), "users", schema="worthjob")
    op.create_check_constraint(op.f("ck_users_plan"), "users", "plan IN ('free', 'plus', 'pro')", schema="worthjob")


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("UPDATE worthjob.users SET plan = 'plus' WHERE plan = 'pro'")
    op.drop_constraint(op.f("ck_users_plan"), "users", schema="worthjob")
    op.create_check_constraint(op.f("ck_users_plan"), "users", "plan IN ('free', 'plus')", schema="worthjob")
