"""add scores.merits_penalty_deduction

Revision ID: f4b8d2a1c3e5
Revises: e3a7c1b9d2f4
Create Date: 2026-10-14
"""
from typing import Union
from alembic import op
import sqlalchemy as sa

revision: str = "f4b8d2a1c3e5"
down_revision: Union[str, None] = "e3a7c1b9d2f4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("scores", sa.Column(
        "merits_penalty_deduction", sa.Integer(),
        nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("scores", "merits_penalty_deduction")
