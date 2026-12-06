"""add penalties table

Revision ID: e3a7c1b9d2f4
Revises: 3ee73d965d2e
Create Date: 2026-10-14

"""
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "e3a7c1b9d2f4"
down_revision: Union[str, None] = "3ee73d965d2e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "penalties",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("character_id", sa.Integer(), nullable=False),
        sa.Column("season_id", sa.Integer(), nullable=False),
        sa.Column("penalty_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=True),
        sa.Column("as_farming", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("recorded_by", sa.String(length=64), nullable=True),
        sa.Column("recorded_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["character_id"], ["members.character_id"]),
        sa.ForeignKeyConstraint(["season_id"], ["seasons.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_penalty_member_season", "penalties", ["character_id", "season_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_penalty_member_season", table_name="penalties")
    op.drop_table("penalties")
