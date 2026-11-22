"""retrieval_method_extract

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-22 10:07:43.249147

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0008'
down_revision: Union[str, Sequence[str], None] = '0007'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema.

    Rules (migrations/README.md): tables live in the WorthJob schema, and every
    new table must run ``ALTER TABLE ... ENABLE ROW LEVEL SECURITY`` (ADR-015).
    After editing, export SQL with scripts/export_sql_migrations.
    """
    # Tavily Extract retrieval fallback (GAPS G-120): allow retrieval_method = 'extract'
    op.drop_constraint(op.f("ck_jobs_retrieval_method"), "jobs", schema="worthjob")
    op.create_check_constraint(
        op.f("ck_jobs_retrieval_method"),
        "jobs",
        "retrieval_method IN ('fetch', 'manual', 'apify', 'extract')",
        schema="worthjob",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("UPDATE worthjob.jobs SET retrieval_method = 'fetch' WHERE retrieval_method = 'extract'")
    op.drop_constraint(op.f("ck_jobs_retrieval_method"), "jobs", schema="worthjob")
    op.create_check_constraint(
        op.f("ck_jobs_retrieval_method"),
        "jobs",
        "retrieval_method IN ('fetch', 'manual', 'apify')",
        schema="worthjob",
    )
