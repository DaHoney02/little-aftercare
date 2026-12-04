"""Add per-user JWT revocation version.

Revision ID: c4718a2f6d10
Revises: 9a7685053cd5
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c4718a2f6d10"
down_revision: Union[str, Sequence[str], None] = "9a7685053cd5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("token_version", sa.Integer(), server_default="0", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("users", "token_version")
