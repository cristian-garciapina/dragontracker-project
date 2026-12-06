"""add gamebot tables (cases + decisions)

Revision ID: b7e4a1f9c2d6
Revises: f4b8d2a1c3e5
Create Date: 2026-11-13

Hand-written (no autogenerate): autogenerate would also pick up the
burns.merits_gained column that was added outside Alembic.
"""
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "b7e4a1f9c2d6"
down_revision: Union[str, None] = "f4b8d2a1c3e5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "gamebot_cases",
        sa.Column("id", sa.Integer(), nullable=False),
        # Task type. Keeps the inbox shared by every future gamebot task.
        sa.Column("task", sa.String(length=32), nullable=False,
                  server_default="rally_burn"),
        # Bot-supplied idempotency key (launcher + target + detection time).
        sa.Column("case_key", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False,
                  server_default="pending"),
        # Member read off the profile (may match no known member).
        sa.Column("character_id", sa.Integer(), nullable=True),
        sa.Column("target_name_raw", sa.String(length=128), nullable=True),
        sa.Column("attacker_name_raw", sa.String(length=128), nullable=True),
        sa.Column("attacker_coords", sa.String(length=32), nullable=True),
        sa.Column("target_coords", sa.String(length=32), nullable=True),
        # All timestamps are UTC.
        sa.Column("detected_at", sa.DateTime(), nullable=True),
        sa.Column("ended_at", sa.DateTime(), nullable=True),
        sa.Column("before_at", sa.DateTime(), nullable=True),
        sa.Column("after_at", sa.DateTime(), nullable=True),
        # 'burned' | 'repelled' (a 'cancelled' case is normally not sent).
        sa.Column("outcome", sa.String(length=16), nullable=True),
        sa.Column("power_before", sa.Integer(), nullable=True),
        sa.Column("power_after", sa.Integer(), nullable=True),
        sa.Column("merits_before", sa.Integer(), nullable=True),
        sa.Column("merits_after", sa.Integer(), nullable=True),
        # Per-field OCR confidence, as JSON.
        sa.Column("confidence", sa.JSON(), nullable=True),
        # Screenshot paths on Aegis (NOT under /static).
        sa.Column("screenshot_before", sa.String(length=512), nullable=True),
        sa.Column("screenshot_after", sa.String(length=512), nullable=True),
        sa.Column("bot_version", sa.String(length=32), nullable=True),
        sa.Column("bot_config_hash", sa.String(length=64), nullable=True),
        # Raw JSON payload received, so nothing is lost for future tasks.
        sa.Column("payload", sa.JSON(), nullable=True),
        # burns.id created on acceptance (plain int, no FK: a deleted burn
        # must not break the case history).
        sa.Column("burn_id", sa.Integer(), nullable=True),
        sa.Column("recompute_ok", sa.Boolean(), nullable=True),
        sa.Column("received_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("case_key", name="uq_gamebot_case_key"),
    )
    op.create_index(
        "ix_gamebot_cases_status", "gamebot_cases", ["status"]
    )

    op.create_table(
        "gamebot_decisions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("case_id", sa.Integer(), nullable=False),
        # 'accepted' | 'modified' | 'rejected'
        sa.Column("decision", sa.String(length=16), nullable=False),
        # Reason picked from a list when rejected.
        sa.Column("reject_reason", sa.String(length=32), nullable=True),
        sa.Column("values_bot", sa.JSON(), nullable=True),
        sa.Column("values_final", sa.JSON(), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("decided_by", sa.String(length=64), nullable=True),
        sa.Column("decided_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["case_id"], ["gamebot_cases.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_gamebot_decisions_case", "gamebot_decisions", ["case_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_gamebot_decisions_case", table_name="gamebot_decisions")
    op.drop_table("gamebot_decisions")
    op.drop_index("ix_gamebot_cases_status", table_name="gamebot_cases")
    op.drop_table("gamebot_cases")
