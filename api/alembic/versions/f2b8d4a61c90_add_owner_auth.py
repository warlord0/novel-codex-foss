"""add owner_auth

The single owner's password hash, cookie-signing secret and API token hash.

Revision ID: f2b8d4a61c90
Revises: e5a1c0b7d3f2
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f2b8d4a61c90"
down_revision: str | Sequence[str] | None = "e5a1c0b7d3f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "owner_auth",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("password_hash", sa.String(), nullable=False),
        sa.Column("session_secret", sa.String(), nullable=False),
        sa.Column("api_token_hash", sa.String(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("owner_auth")
