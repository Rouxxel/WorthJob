"""
Export every Alembic revision to plain SQL files in the root migrations/ folder.

For each revision NNNN_<slug> this writes (ADR-014, migrations/README.md):

    migrations/NNNN_<slug>.up.sql     forward migration
    migrations/NNNN_<slug>.down.sql   rollback

Output is deterministic (no timestamps), so CI can regenerate the files and
fail on any difference (`git diff --exit-code migrations/`).

Usage (from the repository root, with the backend virtualenv):
    backend/.venv/Scripts/python scripts/export_sql_migrations.py      # Windows
    backend/.venv/bin/python scripts/export_sql_migrations.py          # Unix
    ... --check   # exit 1 if any file would change (no writes)
"""

import argparse
import io
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
MIGRATIONS_DIR = REPO_ROOT / "migrations"

sys.path.insert(0, str(BACKEND_DIR))
#Offline export never connects to a database; provide a throwaway secret if none is set
os.environ.setdefault("JWT_SECRET", "offline-sql-export-" + "x" * 40)

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from alembic.script import ScriptDirectory  # noqa: E402

HEADER = """-- =============================================================================
-- WorthJob migration {rev} ({slug}) — {direction}
-- Previous revision: {prev}
-- Generated from Alembic by scripts/export_sql_migrations.py — DO NOT EDIT BY HAND.
-- Apply in order with: psql "$MIGRATIONS_DATABASE_URL" -f migrations/{name}
-- =============================================================================

"""


def _render(cfg: Config, direction: str, target: str) -> str:
    buffer = io.StringIO()
    cfg.output_buffer = buffer
    if direction == "up":
        command.upgrade(cfg, target, sql=True)
    else:
        command.downgrade(cfg, target, sql=True)
    return buffer.getvalue().strip() + "\n"


def export(check_only: bool) -> int:
    """Write (or check) the SQL files. Returns the number of files that differ."""
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(MIGRATIONS_DIR / "alembic"))
    script = ScriptDirectory.from_config(cfg)
    revisions = list(reversed(list(script.walk_revisions())))
    expected = {}
    for revision in revisions:
        if isinstance(revision.down_revision, tuple):
            raise SystemExit(f"Merge revision {revision.revision} is not supported; keep history linear")
        prev = revision.down_revision or "base"
        stem = Path(revision.path).stem
        slug = stem.split("_", 1)[1] if "_" in stem else stem
        up_target = f"{prev}:{revision.revision}" if prev != "base" else revision.revision
        down_target = f"{revision.revision}:{prev}"
        for direction, target in (("up", up_target), ("down", down_target)):
            name = f"{stem}.{direction}.sql"
            body = HEADER.format(
                rev=revision.revision, slug=slug, direction=direction, prev=prev, name=name
            ) + _render(cfg, direction, target)
            expected[MIGRATIONS_DIR / name] = body

    differing = 0
    for path, body in expected.items():
        current = path.read_text(encoding="utf-8") if path.exists() else None
        if current != body:
            differing += 1
            print(f"{'outdated' if check_only else 'wrote'}: {path.relative_to(REPO_ROOT)}")
            if not check_only:
                path.write_text(body, encoding="utf-8", newline="\n")
    for stale in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if stale not in expected:
            differing += 1
            print(f"{'stale' if check_only else 'removed'}: {stale.relative_to(REPO_ROOT)}")
            if not check_only:
                stale.unlink()
    print(f"{len(revisions)} revision(s), {differing} file(s) {'differ' if check_only else 'updated'}")
    return differing


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--check", action="store_true", help="only report differences")
    args = parser.parse_args()
    sys.exit(1 if export(args.check) and args.check else 0)
