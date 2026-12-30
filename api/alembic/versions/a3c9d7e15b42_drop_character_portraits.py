"""drop character portraits

The character portrait feature was removed. Existing portrait files under
uploads/character-portraits are left on disk; delete the folder if you want
the space back.

Revision ID: a3c9d7e15b42
Revises: f2b8d4a61c90
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a3c9d7e15b42"
down_revision: str | Sequence[str] | None = "f2b8d4a61c90"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COLUMNS = ("portrait_image", "portrait_x", "portrait_y", "portrait_zoom")


def upgrade() -> None:
    # SQLite DROP COLUMN; nothing (index, trigger, view) references these columns.
    for column in _COLUMNS:
        op.execute(f"ALTER TABLE characters DROP COLUMN {column}")


def downgrade() -> None:
    op.add_column("characters", sa.Column("portrait_image", sa.String(), nullable=True))
    defaults = (("portrait_x", "50.0"), ("portrait_y", "20.0"), ("portrait_zoom", "1.0"))
    for column, default in defaults:
        op.add_column(
            "characters",
            sa.Column(column, sa.Float(), nullable=False, server_default=default),
        )
