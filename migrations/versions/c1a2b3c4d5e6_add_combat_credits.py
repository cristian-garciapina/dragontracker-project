"""add combat_credits table

Revision ID: c1a2b3c4d5e6
Revises: 8e7d6c5b4a30
Create Date: 2026-10-07

Combat credits: staff-declared war-merit amounts that offset a farming
window's deduction for specific players who fought during that window.
Capped in scoring.py at the window's own deduction, so a credit can only
cancel part of what the window removed — never add free merits, and never
take effect before the window is active (a pending window deducts 0 ->
cap 0 -> credit 0).
"""
from alembic import op
import sqlalchemy as sa

revision = "c1a2b3c4d5e6"
down_revision = "8e7d6c5b4a30"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "combat_credits",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("season_id", sa.Integer(), nullable=False),
        sa.Column("window_id", sa.Integer(), nullable=False),
        sa.Column("character_id", sa.Integer(), nullable=False),
        sa.Column("merits_credited", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["season_id"], ["seasons.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["window_id"], ["season_farming_windows.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["character_id"], ["members.character_id"]),
        sa.UniqueConstraint("window_id", "character_id", name="uq_combat_credit_window_char"),
    )
    op.create_index("ix_combat_credit_season", "combat_credits", ["season_id"])
    op.create_index("ix_combat_credit_window", "combat_credits", ["window_id"])


def downgrade():
    op.drop_index("ix_combat_credit_window", table_name="combat_credits")
    op.drop_index("ix_combat_credit_season", table_name="combat_credits")
    op.drop_table("combat_credits")
