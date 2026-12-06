"""SQLAlchemy 2.0 models for Dragontracker.

Schema design follows brief section 5.3:
- Core tables: alliances, members, snapshots, stats, seasons
- Annotation tables: member_events, burns
- Extensibility tables: axes, categories, event_types, settings
- Audit table: audit_log
"""
from __future__ import annotations

from datetime import date, datetime, time
from typing import Optional

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    CheckConstraint,
    Index,
    Time,)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


# ============================================================================
# CORE DOMAIN TABLES
# ============================================================================


class Alliance(Base):
    __tablename__ = "alliances"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    kingdom_number: Mapped[int] = mapped_column(Integer, nullable=False)
    tag: Mapped[Optional[str]] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Season(Base):
    __tablename__ = "seasons"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[Optional[date]] = mapped_column(Date)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    start_snapshot_id: Mapped[Optional[int]] = mapped_column(ForeignKey("snapshots.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    snapshots: Mapped[list["Snapshot"]] = relationship(
        back_populates="season",
        foreign_keys="Snapshot.season_id",
    )
    farming_windows: Mapped[list["SeasonFarmingWindow"]] = relationship(
        back_populates="season", cascade="all, delete-orphan"
    )
    farming_windows: Mapped[list["SeasonFarmingWindow"]] = relationship(
        back_populates="season", cascade="all, delete-orphan"
    )
    burns: Mapped[list["Burn"]] = relationship(back_populates="season")


class Member(Base):
    __tablename__ = "members"

    character_id: Mapped[int] = mapped_column(primary_key=True)
    current_name: Mapped[str] = mapped_column(String(64), nullable=False)
    alliance_id: Mapped[Optional[int]] = mapped_column(ForeignKey("alliances.id"))
    in_alliance: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    stats: Mapped[list["Stat"]] = relationship(back_populates="member")
    events: Mapped[list["MemberEvent"]] = relationship(back_populates="member")
    burns: Mapped[list["Burn"]] = relationship(back_populates="member")


class Snapshot(Base):
    __tablename__ = "snapshots"

    id: Mapped[int] = mapped_column(primary_key=True)
    season_id: Mapped[int] = mapped_column(ForeignKey("seasons.id"), nullable=False)
    date_start: Mapped[date] = mapped_column(Date, nullable=False)
    date_end: Mapped[date] = mapped_column(Date, nullable=False)
    source_filename: Mapped[str] = mapped_column(String(128), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    ingested_by: Mapped[Optional[str]] = mapped_column(String(64))

    season: Mapped["Season"] = relationship(
        back_populates="snapshots",
        foreign_keys=[season_id],
    )
    stats: Mapped[list["Stat"]] = relationship(back_populates="snapshot")

    __table_args__ = (
        UniqueConstraint(
            "source_filename", "date_start", "date_end", name="uq_snapshot_source"
        ),
        Index("ix_snapshot_season_dates", "season_id", "date_start", "date_end"),
    )


class Stat(Base):
    __tablename__ = "stats"

    id: Mapped[int] = mapped_column(primary_key=True)
    snapshot_id: Mapped[int] = mapped_column(ForeignKey("snapshots.id"), nullable=False)
    character_id: Mapped[int] = mapped_column(
        ForeignKey("members.character_id"), nullable=False
    )
    rank: Mapped[Optional[int]] = mapped_column(Integer)

    # Identity / power
    power: Mapped[int] = mapped_column(Integer, nullable=False)
    peak_power: Mapped[Optional[int]] = mapped_column(Integer)

    # PvP combat
    deaths_t45: Mapped[int] = mapped_column(Integer, default=0)
    destruction_time: Mapped[int] = mapped_column(Integer, default=0)

    # Merits (the central metric)
    merits_total: Mapped[int] = mapped_column(Integer, default=0)
    merits_infantry: Mapped[int] = mapped_column(Integer, default=0)
    merits_cavalry: Mapped[int] = mapped_column(Integer, default=0)
    merits_archers: Mapped[int] = mapped_column(Integer, default=0)
    merits_magic: Mapped[int] = mapped_column(Integer, default=0)
    merits_other: Mapped[int] = mapped_column(Integer, default=0)

    # Support
    healing_t45: Mapped[int] = mapped_column(Integer, default=0)

    # Economy
    harvest: Mapped[int] = mapped_column(Integer, default=0)
    build_time: Mapped[int] = mapped_column(Integer, default=0)

    # Alliance contribution
    alliance_donations: Mapped[int] = mapped_column(Integer, default=0)
    behemoth_victories: Mapped[int] = mapped_column(Integer, default=0)

    snapshot: Mapped["Snapshot"] = relationship(back_populates="stats")
    member: Mapped["Member"] = relationship(back_populates="stats")

    __table_args__ = (
        UniqueConstraint("snapshot_id", "character_id", name="uq_stat_snapshot_member"),
        Index("ix_stat_member_snapshot", "character_id", "snapshot_id"),
    )


# ============================================================================
# ANNOTATION TABLES
# ============================================================================


class MemberEvent(Base):
    """Generic event sourcing for staff annotations.

    Used for warnings, promotions, absences, recruitment, departure, etc.
    Burns have their own dedicated table because they have richer structure.
    """

    __tablename__ = "member_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    character_id: Mapped[int] = mapped_column(
        ForeignKey("members.character_id"), nullable=False
    )
    event_type: Mapped[str] = mapped_column(
        ForeignKey("event_types.code"), nullable=False
    )
    event_date: Mapped[date] = mapped_column(Date, nullable=False)
    detected_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    detected_by: Mapped[Optional[str]] = mapped_column(String(64))
    notes: Mapped[Optional[str]] = mapped_column(Text)
    event_metadata: Mapped[Optional[dict]] = mapped_column(JSON)
    validated: Mapped[bool] = mapped_column(Boolean, default=True)

    member: Mapped["Member"] = relationship(back_populates="events")

    __table_args__ = (
        Index("ix_event_member_date", "character_id", "event_date"),
    )


class Burn(Base):
    """Dedicated table for burn events (multiple per member per season possible).

    Burns are tracked separately from member_events because they carry
    structured power_before / power_after fields used for score compensation.
    """

    __tablename__ = "burns"

    id: Mapped[int] = mapped_column(primary_key=True)
    character_id: Mapped[int] = mapped_column(
        ForeignKey("members.character_id"), nullable=False
    )
    season_id: Mapped[int] = mapped_column(ForeignKey("seasons.id"), nullable=False)
    burn_date: Mapped[date] = mapped_column(Date, nullable=False)
    power_before: Mapped[Optional[int]] = mapped_column(Integer)
    power_after: Mapped[Optional[int]] = mapped_column(Integer)
    merits_gained: Mapped[Optional[int]] = mapped_column(Integer)
    target: Mapped[Optional[str]] = mapped_column(String(64))
    notes: Mapped[Optional[str]] = mapped_column(Text)
    recorded_by: Mapped[Optional[str]] = mapped_column(String(64))
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    member: Mapped["Member"] = relationship(back_populates="burns")
    season: Mapped["Season"] = relationship(back_populates="burns")

    __table_args__ = (
        Index("ix_burn_member_season", "character_id", "season_id"),
    )


class Penalty(Base):
    """Staff-applied merit penalty on a single day (distinct from Burn).

    Removes war-effort merits for one day. `amount` NULL = the whole day's
    war merits; otherwise exactly `amount`. `as_farming` True reclassifies the
    removed merits as farming (shown mustard) instead of destroying them (red).
    """

    __tablename__ = "penalties"

    id: Mapped[int] = mapped_column(primary_key=True)
    character_id: Mapped[int] = mapped_column(
        ForeignKey("members.character_id"), nullable=False
    )
    season_id: Mapped[int] = mapped_column(ForeignKey("seasons.id"), nullable=False)
    penalty_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[Optional[int]] = mapped_column(Integer)
    as_farming: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    recorded_by: Mapped[Optional[str]] = mapped_column(String(64))
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        Index("ix_penalty_member_season", "character_id", "season_id"),
    )


# ============================================================================
# EXTENSIBILITY TABLES (staff-editable without code changes)
# ============================================================================


class Axis(Base):
    """Scoring axis definition. Staff can enable/disable, reweight, rename."""

    __tablename__ = "axes"

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    source_field: Mapped[str] = mapped_column(String(64), nullable=False)
    is_delta: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_core: Mapped[bool] = mapped_column(Boolean, default=True)
    weight: Mapped[float] = mapped_column(Float, nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    color: Mapped[Optional[str]] = mapped_column(String(16))


class Category(Base):
    """S/A/B/C/D categorization. Thresholds editable by staff."""

    __tablename__ = "categories"

    code: Mapped[str] = mapped_column(String(8), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(32), nullable=False)
    min_score: Mapped[float] = mapped_column(Float, nullable=False)
    max_score: Mapped[float] = mapped_column(Float, nullable=False)
    color: Mapped[str] = mapped_column(String(16), nullable=False)
    icon: Mapped[Optional[str]] = mapped_column(String(32))
    display_order: Mapped[int] = mapped_column(Integer, default=0)


class EventType(Base):
    """Event type definitions for member_events. Staff can add new types."""

    __tablename__ = "event_types"

    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(64), nullable=False)
    icon: Mapped[Optional[str]] = mapped_column(String(32))
    color: Mapped[Optional[str]] = mapped_column(String(16))
    description: Mapped[Optional[str]] = mapped_column(Text)
    requires_date: Mapped[bool] = mapped_column(Boolean, default=True)
    affects_dormant: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    editable_by: Mapped[str] = mapped_column(String(16), default="staff")


class Setting(Base):
    """Generic key/value store for system-wide settings.

    Used for scoring weights, thresholds, time windows, exigence ratios, etc.
    """

    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON, nullable=False)
    value_type: Mapped[str] = mapped_column(String(16), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    editable_by: Mapped[str] = mapped_column(String(16), default="staff")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )
    updated_by: Mapped[Optional[str]] = mapped_column(String(64))


# ============================================================================
# AUDIT
# ============================================================================


class AuditLog(Base):
    """Trace of every staff-side modification on settings/axes/categories/etc."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    user: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    target_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_id: Mapped[str] = mapped_column(String(64), nullable=False)
    old_value: Mapped[Optional[dict]] = mapped_column(JSON)
    new_value: Mapped[Optional[dict]] = mapped_column(JSON)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        Index("ix_audit_target", "target_type", "target_id"),
        Index("ix_audit_timestamp", "timestamp"),
    )


# ============================================================================
# SCORES (computed by scoring.py, persisted for history)
# ============================================================================


class Score(Base):
    """Computed score for a member at a given snapshot.

    One row per (snapshot_id, character_id). Recomputed when settings change
    or a new snapshot is ingested. History is preserved across recomputes
    by inserting new rows with a fresh computed_at.
    """

    __tablename__ = "scores"

    id: Mapped[int] = mapped_column(primary_key=True)
    season_id: Mapped[int] = mapped_column(ForeignKey("seasons.id"), nullable=False)
    snapshot_id: Mapped[int] = mapped_column(
        ForeignKey("snapshots.id"), nullable=False
    )
    start_snapshot_id: Mapped[int] = mapped_column(
        ForeignKey("snapshots.id"), nullable=False
    )
    character_id: Mapped[int] = mapped_column(
        ForeignKey("members.character_id"), nullable=False
    )

    # Raw inputs (denormalized for traceability)
    start_power: Mapped[int] = mapped_column(Integer, nullable=False)
    end_power: Mapped[int] = mapped_column(Integer, nullable=False)
    merits_cumulative: Mapped[int] = mapped_column(Integer, default=0)
    merits_farmed_deduction: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    merits_burn_deduction: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    merits_penalty_deduction: Mapped[int] = mapped_column(Integer, default=0, nullable=False, server_default="0")
    merits_effective: Mapped[Optional[int]] = mapped_column(Integer)
    deaths_t45: Mapped[int] = mapped_column(Integer, default=0)
    healing_t45: Mapped[int] = mapped_column(Integer, default=0)

    # Computed
    mp_ratio: Mapped[float] = mapped_column(Float, nullable=False)
    grade: Mapped[Optional[str]] = mapped_column(String(2))  # 'S'|'A'|'B'|'C'|'D' or NULL for farm
    primary_role: Mapped[Optional[str]] = mapped_column(String(16))  # 'infantry'|'cavalry'|'archers'|'magic'|'other' or NULL
    status: Mapped[str] = mapped_column(String(8), nullable=False)
    # 'KEEP' | 'WATCH' | 'EXPEL' | 'FARM'

    is_farm_account: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    computed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        Index("ix_score_season_snapshot", "season_id", "snapshot_id"),
        Index("ix_score_member_snapshot", "character_id", "snapshot_id"),
    )


# ============================================================================
# AUTH (users + server-side sessions)
# ============================================================================


class User(Base):
    """Authenticated account. Linked optionally to a Member via character_id."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    role: Mapped[str] = mapped_column(String(16), default="member", nullable=False)
    # 'staff' = R4/R5 with full UI access; 'member' = own-stats view.

    character_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("members.character_id")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    # Self-service registration metadata
    pending_approval: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    submitted_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    submitted_in_game_name: Mapped[Optional[str]] = mapped_column(String(64))
    submitted_rank: Mapped[Optional[str]] = mapped_column(String(8))
    submitted_server: Mapped[Optional[int]] = mapped_column(Integer)
    submitted_alliance_tag: Mapped[Optional[str]] = mapped_column(String(16))
    discord_id: Mapped[Optional[str]] = mapped_column(String(32), index=True)
    email: Mapped[Optional[str]] = mapped_column(String(120), unique=True, index=True)
    signup_screenshot_path: Mapped[Optional[str]] = mapped_column(String(255))

    sessions: Mapped[list["UserSession"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class StaffEvent(Base):
    """Audit log for staff actions on applications and registrations.

    Polymorphic: entity_type is 'application' or 'registration', entity_id
    references the row at the time of the action. entity_ref stores a human
    identifier (reference / username) so post-delete lookups still show
    something meaningful.
    """
    __tablename__ = "staff_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(16), nullable=False)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False)
    entity_ref: Mapped[Optional[str]] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(24), nullable=False)
    detail: Mapped[Optional[str]] = mapped_column(String(64))
    actor: Mapped[str] = mapped_column(String(64), nullable=False)
    at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    __table_args__ = (
        Index("ix_staff_events_lookup", "entity_type", "entity_id", "at"),
    )


class UserSession(Base):
    """Server-side session record. The session_id is the value stored in the
    httpOnly cookie sent to the browser.
    """

    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    ip: Mapped[Optional[str]] = mapped_column(String(45))
    user_agent: Mapped[Optional[str]] = mapped_column(String(256))

    user: Mapped["User"] = relationship(back_populates="sessions")

    __table_args__ = (
        Index("ix_session_expires", "expires_at"),
    )



class Application(Base):
    """Recruitment application submitted via the public /apply form.

    Reviewed by staff via /staff/applications. Status starts at 'new'
    and is updated by staff (new | reviewing | accepted | rejected).
    """

    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(primary_key=True)
    in_game_name: Mapped[str] = mapped_column(String(64), nullable=False)
    player_id: Mapped[int] = mapped_column(Integer, nullable=False)
    current_alliance: Mapped[Optional[str]] = mapped_column(String(64))
    server: Mapped[int] = mapped_column(Integer, nullable=False)
    motivation: Mapped[str] = mapped_column(Text, nullable=False)
    discord_handle: Mapped[Optional[str]] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    status: Mapped[str] = mapped_column(String(16), default="new", nullable=False)
    reviewed_by: Mapped[Optional[str]] = mapped_column(String(64))
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    reference: Mapped[Optional[str]] = mapped_column(String(20), unique=True)
    public_reason: Mapped[Optional[str]] = mapped_column(Text)
    status_updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    screenshot_path: Mapped[Optional[str]] = mapped_column(String(255))

    __table_args__ = (
        Index("ix_app_status", "status"),
        Index("ix_app_created", "created_at"),
    )



class PlayerNote(Base):
    """Staff-only traceability note attached to a member.

    Multiple notes per member. Never shown to non-staff users.
    Table already exists in DB (created via SQL); this model matches
    that schema exactly.
    """

    __tablename__ = "player_notes"

    id: Mapped[int] = mapped_column(primary_key=True)
    character_id: Mapped[int] = mapped_column(
        ForeignKey("members.character_id", ondelete="CASCADE"), nullable=False
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        Index("ix_player_notes_char", "character_id"),
        Index("ix_player_notes_created", "created_at"),
    )


# ============================================================================
# ALLIANCE EVENTS (Mobilisation, Seuil de la Guerre, etc.)
# ============================================================================


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    date_start: Mapped[date] = mapped_column(Date, nullable=False)
    date_end: Mapped[date] = mapped_column(Date, nullable=False)
    season_id: Mapped[int] = mapped_column(ForeignKey("seasons.id"), nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    created_by: Mapped[Optional[str]] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    start_time: Mapped[Optional[time]] = mapped_column(Time)
    end_time: Mapped[Optional[time]] = mapped_column(Time)
    discord_message_id: Mapped[Optional[str]] = mapped_column(String(32))
    discord_channel_id: Mapped[Optional[str]] = mapped_column(String(32))
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="ranking")
    event_time: Mapped[Optional[time]] = mapped_column(Time)
    info_url: Mapped[Optional[str]] = mapped_column(String(512))
    # Legacy columns kept for NOT NULL constraint on old rows; not used by app.
    event_type: Mapped[str] = mapped_column(String(32), nullable=False, default="event")
    event_date: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)

    season: Mapped["Season"] = relationship()
    participations: Mapped[list["EventParticipation"]] = relationship(
        back_populates="event", cascade="all, delete-orphan"
    )
    rsvps: Mapped[list["EventRsvp"]] = relationship(
        back_populates="event", cascade="all, delete-orphan"
    )


class EventParticipation(Base):
    __tablename__ = "event_participations"
    __table_args__ = (UniqueConstraint("event_id", "character_id", name="uq_event_char"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), nullable=False)
    character_id: Mapped[int] = mapped_column(ForeignKey("members.character_id"), nullable=False)
    points: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    is_eligible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    event: Mapped["Event"] = relationship(back_populates="participations")
    member: Mapped["Member"] = relationship()


class EventRsvp(Base):
    __tablename__ = "event_rsvps"
    __table_args__ = (
        UniqueConstraint("event_id", "character_id", name="uq_event_rsvps_event_char"),
        CheckConstraint("status IN ('yes','no')", name="ck_event_rsvps_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    character_id: Mapped[int] = mapped_column(
        ForeignKey("members.character_id"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(8), nullable=False)
    responded_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow
    )

    event: Mapped["Event"] = relationship(back_populates="rsvps")
    member: Mapped["Member"] = relationship()

class SeasonFarmingWindow(Base):
    __tablename__ = "season_farming_windows"

    id: Mapped[int] = mapped_column(primary_key=True)
    season_id: Mapped[int] = mapped_column(
        ForeignKey("seasons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    date_start: Mapped[date] = mapped_column(Date, nullable=False)
    date_end: Mapped[date] = mapped_column(Date, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)

    season: Mapped["Season"] = relationship(back_populates="farming_windows")

class CombatCredit(Base):
    """War-merit credit that offsets a farming window's deduction for a player.

    Declared by staff when a real battle happened inside a window that also
    caught farming. The credited amount is a human-declared war-merit figure
    (not a measurement — the export does not separate war from farm merits).
    In scoring it is capped at what the window actually deducted from that
    player, so it can only cancel part of the deduction, never add free
    merits, and has no effect until the window is active.
    """

    __tablename__ = "combat_credits"

    id: Mapped[int] = mapped_column(primary_key=True)
    season_id: Mapped[int] = mapped_column(
        ForeignKey("seasons.id", ondelete="CASCADE"), nullable=False, index=True
    )
    window_id: Mapped[int] = mapped_column(
        ForeignKey("season_farming_windows.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    character_id: Mapped[int] = mapped_column(
        ForeignKey("members.character_id"), nullable=False
    )
    merits_credited: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[Optional[str]] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("window_id", "character_id", name="uq_combat_credit_window_char"),
    )


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

# ============================================================================
# SECRETS (Fernet-encrypted key/value store for external API tokens)
# ============================================================================


class Secret(Base):
    """Encrypted key/value store for external secrets (Farlight JWT, etc.).

    Values are encrypted at rest with Fernet (EV_SECRETS_KEY in env).
    Callers must go through app/secrets_store.py, never touch this table
    directly to read/write values.
    """

    __tablename__ = "secrets"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value_encrypted: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    secret_metadata: Mapped[Optional[dict]] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )
    updated_by: Mapped[Optional[str]] = mapped_column(String(64))

# ============================================================================
# PENDING UPLOADS (staff xlsx conflict resolution)
# ============================================================================
class PendingUpload(Base):
    """Cached xlsx uploads awaiting staff confirmation to replace an existing
    snapshot on the same (season_id, date_start, date_end) key.

    The blob is stored in DB rather than /tmp so the whole flow is atomic,
    transactional, backed up by the nightly dump, and immune to orphaned
    files. Tokens are stored HASHED (SHA-256); the raw signed token lives
    only in the redirect URL / staff cookie. Rows expire ~30 minutes after
    creation; expired rows are pruned lazily on consume + optional cron.
    """

    __tablename__ = "pending_uploads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    content_size: Mapped[int] = mapped_column(Integer, nullable=False)
    season_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("seasons.id", ondelete="CASCADE"), nullable=False
    )
    date_start: Mapped[date] = mapped_column(Date, nullable=False)
    date_end: Mapped[date] = mapped_column(Date, nullable=False)
    conflict_snapshot_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("snapshots.id", ondelete="SET NULL"), nullable=True
    )
    uploaded_by: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )


class FarlightPullRun(Base):
    """One row per run_pull() invocation. See app/farlight_pull.py."""
    __tablename__ = "farlight_pull_runs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    trigger: Mapped[str] = mapped_column(String(16), nullable=False)
    duration_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    rows_ingested: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    snapshots_created: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    snapshot_ids_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    summary_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

class Migration(Base):
    """Inter-kingdom migration event. IN = arrival into K544, OUT = departure.

    Not linked to `members` via FK: a migrant may be unknown to our DB (never
    seen in a topN snapshot). See migrations-tracker-spec.md.
    """
    __tablename__ = "migrations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    character_id: Mapped[int] = mapped_column(Integer, nullable=False)
    direction: Mapped[str] = mapped_column(String(3), nullable=False)  # 'IN' | 'OUT'
    other_kingdom: Mapped[int] = mapped_column(Integer, nullable=False)
    migration_date: Mapped[date] = mapped_column(Date, nullable=False)
    migration_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    power_at_migration: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    name_at_migration: Mapped[str] = mapped_column(String(64), nullable=False)
    source_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "character_id", "direction", "migration_date", "other_kingdom",
            name="uq_migration",
        ),
        CheckConstraint("direction IN ('IN', 'OUT')", name="ck_migration_direction"),
        Index("ix_migration_character", "character_id"),
        Index("ix_migration_date", "migration_date"),
        Index("ix_migration_direction", "direction"),
    )



class HeroRef(Base):
    __tablename__ = "heroes_ref"
    title: Mapped[Optional[str]] = mapped_column(String(96))
    hero_class: Mapped[Optional[str]] = mapped_column(String(16))
    generation: Mapped[Optional[int]] = mapped_column(Integer)
    has_awaken: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    skill1: Mapped[Optional[str]] = mapped_column(String(64))
    skill2: Mapped[Optional[str]] = mapped_column(String(64))
    skill3: Mapped[Optional[str]] = mapped_column(String(64))
    skill4: Mapped[Optional[str]] = mapped_column(String(64))
    awaken_name: Mapped[Optional[str]] = mapped_column(String(64))
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    type: Mapped[Optional[str]] = mapped_column(String(16))
    rarity: Mapped[Optional[str]] = mapped_column(String(16))
    icon: Mapped[Optional[str]] = mapped_column(String(128))
    __table_args__ = (
        CheckConstraint("type IN ('infantry','mage','marksman','cavalry','flying')", name="ck_hero_type"),
    )


class ArtifactRef(Base):
    __tablename__ = "artifacts_ref"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    rarity: Mapped[Optional[str]] = mapped_column(String(16))
    max_level: Mapped[int] = mapped_column(Integer, default=5)
    icon: Mapped[Optional[str]] = mapped_column(String(128))


class DecorationRef(Base):
    __tablename__ = "decorations_ref"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[Optional[str]] = mapped_column(String(16))
    rarity: Mapped[Optional[str]] = mapped_column(String(16))
    max_level: Mapped[int] = mapped_column(Integer, default=9)
    icon: Mapped[Optional[str]] = mapped_column(String(128))
    __table_args__ = (
        CheckConstraint("category IN ('attack','balanced','defense','gathering','opportunist')", name="ck_deco_category"),
    )


class BehemothRef(Base):
    __tablename__ = "behemoths_ref"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    icon: Mapped[Optional[str]] = mapped_column(String(128))


class VipRef(Base):
    __tablename__ = "vip_ref"
    level: Mapped[int] = mapped_column(primary_key=True)
    perks: Mapped[Optional[dict]] = mapped_column(JSON)


class ResearchNodeRef(Base):
    __tablename__ = "research_nodes_ref"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    tree: Mapped[Optional[str]] = mapped_column(String(16))
    max_level: Mapped[Optional[int]] = mapped_column(Integer)
    meta: Mapped[Optional[dict]] = mapped_column(JSON)
    icon: Mapped[Optional[str]] = mapped_column(String(128))
    __table_args__ = (
        CheckConstraint("tree IN ('economy','military')", name="ck_research_tree"),
    )


class BuildingRef(Base):
    __tablename__ = "buildings_ref"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    type: Mapped[Optional[str]] = mapped_column(String(16))
    max_level: Mapped[Optional[int]] = mapped_column(Integer)
    meta: Mapped[Optional[dict]] = mapped_column(JSON)
    icon: Mapped[Optional[str]] = mapped_column(String(128))
    __table_args__ = (
        CheckConstraint("type IN ('economy','military','healing')", name="ck_building_type"),
    )


class MemberProfile(Base):
    __tablename__ = "member_profiles"
    character_id: Mapped[int] = mapped_column(ForeignKey("members.character_id", ondelete="CASCADE"), primary_key=True)
    gems: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    vip_level: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class MemberTroop(Base):
    __tablename__ = "member_troops"
    character_id: Mapped[int] = mapped_column(ForeignKey("members.character_id", ondelete="CASCADE"), primary_key=True)
    troop_type: Mapped[str] = mapped_column(String(16), primary_key=True)
    tier: Mapped[int] = mapped_column(Integer, primary_key=True)
    count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    __table_args__ = (
        CheckConstraint("troop_type IN ('infantry','mage','marksman','cavalry','flying')", name="ck_troop_type"),
        CheckConstraint("tier BETWEEN 1 AND 5", name="ck_troop_tier"),
    )


class MemberSpeedup(Base):
    __tablename__ = "member_speedups"
    character_id: Mapped[int] = mapped_column(ForeignKey("members.character_id", ondelete="CASCADE"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    days: Mapped[float] = mapped_column(Float, default=0, nullable=False)
    __table_args__ = (
        CheckConstraint("kind IN ('universal','training','building','research')", name="ck_speedup_kind"),
    )


class MemberHero(Base):
    __tablename__ = "member_heroes"
    awakened: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    character_id: Mapped[int] = mapped_column(ForeignKey("members.character_id", ondelete="CASCADE"), primary_key=True)
    hero_id: Mapped[int] = mapped_column(ForeignKey("heroes_ref.id"), primary_key=True)
    skill1: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    skill2: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    skill3: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    skill4: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    stars: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class MemberArtifact(Base):
    __tablename__ = "member_artifacts"
    character_id: Mapped[int] = mapped_column(ForeignKey("members.character_id", ondelete="CASCADE"), primary_key=True)
    artifact_id: Mapped[int] = mapped_column(ForeignKey("artifacts_ref.id"), primary_key=True)
    level: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    exemplar: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class WarpetRef(Base):
    __tablename__ = "warpets_ref"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    pet_type: Mapped[Optional[str]] = mapped_column(String(16))
    icon: Mapped[Optional[str]] = mapped_column(String(128))
    __table_args__ = (
        CheckConstraint("pet_type IN ('cavalry','magic','marksman','infantry','overall')", name="ck_warpet_type"),
    )


class WarpetSkillRef(Base):
    __tablename__ = "warpet_skills_ref"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    pet_slug: Mapped[Optional[str]] = mapped_column(String(64))
    attr_group: Mapped[Optional[str]] = mapped_column(String(16))
    max_stars: Mapped[int] = mapped_column(Integer, default=3)
    icon: Mapped[Optional[str]] = mapped_column(String(128))
    __table_args__ = (
        CheckConstraint("kind IN ('talent','generic')", name="ck_warpet_skill_kind"),
    )


class WarpetBuild(Base):
    __tablename__ = "warpet_builds"
    id: Mapped[int] = mapped_column(primary_key=True)
    character_id: Mapped[int] = mapped_column(ForeignKey("members.character_id", ondelete="CASCADE"), nullable=False)
    name: Mapped[Optional[str]] = mapped_column(String(64))
    pet: Mapped[Optional[str]] = mapped_column(String(64))
    attributes: Mapped[Optional[dict]] = mapped_column(JSON)
    skills: Mapped[Optional[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class MemberDecoration(Base):
    __tablename__ = "member_decorations"
    character_id: Mapped[int] = mapped_column(ForeignKey("members.character_id", ondelete="CASCADE"), primary_key=True)
    deco_id: Mapped[int] = mapped_column(ForeignKey("decorations_ref.id"), primary_key=True)
    level: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Pairing(Base):
    __tablename__ = "pairings"
    character_id: Mapped[int] = mapped_column(ForeignKey("members.character_id", ondelete="CASCADE"), primary_key=True)
    slot: Mapped[int] = mapped_column(Integer, primary_key=True)
    unit_type: Mapped[Optional[str]] = mapped_column(String(16))
    main_hero_id: Mapped[Optional[int]] = mapped_column(ForeignKey("heroes_ref.id"))
    deputy_hero_id: Mapped[Optional[int]] = mapped_column(ForeignKey("heroes_ref.id"))
    warpet_build_id: Mapped[Optional[int]] = mapped_column(ForeignKey("warpet_builds.id", ondelete="SET NULL"))
    artifact1_id: Mapped[Optional[int]] = mapped_column(ForeignKey("artifacts_ref.id"))
    artifact2_id: Mapped[Optional[int]] = mapped_column(ForeignKey("artifacts_ref.id"))
    __table_args__ = (
        CheckConstraint("slot BETWEEN 1 AND 5", name="ck_pairing_slot"),
        CheckConstraint("unit_type IS NULL OR unit_type IN ('cavalry','magic','marksman','infantry','overall')", name="ck_pairing_unit"),
    )

class ResearchAlloc(Base):
    __tablename__ = "research_alloc"
    character_id: Mapped[int] = mapped_column(ForeignKey("members.character_id", ondelete="CASCADE"), primary_key=True)
    faction: Mapped[str] = mapped_column(String(32), primary_key=True)
    economy: Mapped[Optional[dict]] = mapped_column(JSON)
    military: Mapped[Optional[dict]] = mapped_column(JSON)


class BuildingAlloc(Base):
    __tablename__ = "building_alloc"
    character_id: Mapped[int] = mapped_column(ForeignKey("members.character_id", ondelete="CASCADE"), primary_key=True)
    faction: Mapped[str] = mapped_column(String(32), primary_key=True)
    levels: Mapped[Optional[dict]] = mapped_column(JSON)


class WarpetRecommendedSkill(Base):
    __tablename__ = "warpet_recommended_skills"
    pet_slug: Mapped[str] = mapped_column(String(64), primary_key=True)
    skill_slug: Mapped[str] = mapped_column(String(64), primary_key=True)
    display_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

# ============================================================================
# GAMEBOT (Call of Dragons bot inbox — see GAMEBOT-PROJET.md)
# ============================================================================


class GamebotCase(Base):
    """One case dropped by the gamebot, awaiting owner validation.

    `task` keeps the inbox shared across every future gamebot task. The
    first task is `rally_burn` (a member burned by an enemy rally).
    """

    __tablename__ = "gamebot_cases"

    id: Mapped[int] = mapped_column(primary_key=True)
    task: Mapped[str] = mapped_column(String(32), nullable=False, default="rally_burn")
    case_key: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")

    character_id: Mapped[Optional[int]] = mapped_column(Integer)
    target_name_raw: Mapped[Optional[str]] = mapped_column(String(128))
    attacker_name_raw: Mapped[Optional[str]] = mapped_column(String(128))
    attacker_coords: Mapped[Optional[str]] = mapped_column(String(32))
    target_coords: Mapped[Optional[str]] = mapped_column(String(32))

    detected_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    before_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    after_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    outcome: Mapped[Optional[str]] = mapped_column(String(16))
    power_before: Mapped[Optional[int]] = mapped_column(Integer)
    power_after: Mapped[Optional[int]] = mapped_column(Integer)
    merits_before: Mapped[Optional[int]] = mapped_column(Integer)
    merits_after: Mapped[Optional[int]] = mapped_column(Integer)

    confidence: Mapped[Optional[dict]] = mapped_column(JSON)
    screenshot_before: Mapped[Optional[str]] = mapped_column(String(512))
    screenshot_after: Mapped[Optional[str]] = mapped_column(String(512))
    bot_version: Mapped[Optional[str]] = mapped_column(String(32))
    bot_config_hash: Mapped[Optional[str]] = mapped_column(String(64))
    payload: Mapped[Optional[dict]] = mapped_column(JSON)

    burn_id: Mapped[Optional[int]] = mapped_column(Integer)
    recompute_ok: Mapped[Optional[bool]] = mapped_column(Boolean)
    received_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("case_key", name="uq_gamebot_case_key"),
        Index("ix_gamebot_cases_status", "status"),
    )


class GamebotDecision(Base):
    """Log of the owner's decision on a gamebot case (improvement loop)."""

    __tablename__ = "gamebot_decisions"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("gamebot_cases.id"), nullable=False)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    reject_reason: Mapped[Optional[str]] = mapped_column(String(32))
    values_bot: Mapped[Optional[dict]] = mapped_column(JSON)
    values_final: Mapped[Optional[dict]] = mapped_column(JSON)
    comment: Mapped[Optional[str]] = mapped_column(Text)
    decided_by: Mapped[Optional[str]] = mapped_column(String(64))
    decided_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        Index("ix_gamebot_decisions_case", "case_id"),
    )
