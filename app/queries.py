"""
Read-side queries for the dashboard pages.

All functions take a SQLAlchemy session and return plain Python data
(ints, dicts, lists of dicts) so the templates have no SQLAlchemy
objects to dig into.
"""
from __future__ import annotations

import statistics
from datetime import date
from typing import Optional

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from .models import Member, Migration, Score, Season, Snapshot, Stat, User


# --- Season / snapshot resolution ----------------------------------------
def get_active_season(db: Session) -> Optional[Season]:
    return db.scalar(select(Season).where(Season.is_active == True))


def list_seasons_for_picker(db: Session) -> list[Season]:
    """Seasons shown in the UI picker: any season with at least one score
    row, PLUS the active season even if it has no scores yet (so the picker
    stays available right after a new season opens and you can still switch
    back to an archived one). Sorted: active first, then most recent start."""
    picker_ids = set(
        db.execute(select(Score.season_id).distinct()).scalars().all()
    )
    active = get_active_season(db)
    if active is not None:
        picker_ids.add(active.id)
    if not picker_ids:
        return []
    return db.execute(
        select(Season)
        .where(Season.id.in_(picker_ids))
        .order_by(Season.is_active.desc(), Season.start_date.desc())
    ).scalars().all()


def resolve_season_or_active(
    db: Session, season_id: Optional[int]
) -> Optional[Season]:
    """Return the requested season if it exists, else the active season,
    else the most recent closed season (fallback for inter-season UX).
    Invalid IDs silently fall back to active."""
    if season_id:
        season = db.get(Season, season_id)
        if season is not None:
            return season
    active = get_active_season(db)
    if active is not None:
        return active
    # Fallback: no active season -> show the most recent closed one
    # so /dashboard and /roster keep displaying final standings between seasons.
    return db.scalar(
        select(Season)
        .where(Season.is_active == False)  # noqa: E712
        .order_by(Season.end_date.desc().nullslast(), Season.start_date.desc())
    )


def get_scoring_snapshot(db: Session, season: Season) -> Optional[Snapshot]:
    """The latest cumulative snapshot used for the current scores."""
    return db.scalar(
        select(Snapshot)
        .where(Snapshot.season_id == season.id)
        .where(Snapshot.date_start == season.start_date)
        .where(Snapshot.date_end > season.start_date)
        .order_by(Snapshot.date_end.desc())
        .limit(1)
    )


def has_any_scores(db: Session, snapshot_id: int) -> bool:
    n = db.scalar(select(func.count(Score.id)).where(Score.snapshot_id == snapshot_id))
    return (n or 0) > 0


# --- Aggregate KPIs ------------------------------------------------------
def get_grade_distribution(
    db: Session, season_id: int, snapshot_id: int
) -> dict[str, int]:
    rows = db.execute(
        select(Score.grade, func.count(Score.id))
        .where(Score.season_id == season_id)
        .where(Score.snapshot_id == snapshot_id)
        .where(Score.is_farm_account == False)
        .group_by(Score.grade)
    ).all()
    return {grade: count for grade, count in rows if grade is not None}


def get_dashboard_stats(db: Session, season_id: int, snapshot_id: int) -> dict:
    base = (
        lambda f: select(f)
        .where(Score.season_id == season_id)
        .where(Score.snapshot_id == snapshot_id)
    )

    count_scored = (
        db.scalar(base(func.count(Score.id)).where(Score.is_farm_account == False))
        or 0
    )
    count_farm = (
        db.scalar(base(func.count(Score.id)).where(Score.is_farm_account == True))
        or 0
    )
    total_merits = (
        db.scalar(
            base(func.sum(Score.merits_cumulative))
            .where(Score.is_farm_account == False)
        )
        or 0
    )
    mp_avg = db.scalar(
        base(func.avg(Score.mp_ratio)).where(Score.is_farm_account == False)
    )

    powers = db.scalars(
        select(Score.end_power)
        .where(Score.season_id == season_id)
        .where(Score.snapshot_id == snapshot_id)
        .where(Score.is_farm_account == False)
    ).all()
    median_power = int(statistics.median(powers)) if powers else 0

    total_power = db.scalar(
        base(func.sum(Score.end_power)).where(Score.is_farm_account == False)
    ) or 0
    total_merits_net = db.scalar(
        base(func.sum(Score.merits_effective)).where(Score.is_farm_account == False)
    ) or 0
    total_farming = db.scalar(
        base(func.sum(Score.merits_farmed_deduction)).where(Score.is_farm_account == False)
    ) or 0
    total_burn = db.scalar(
        base(func.sum(Score.merits_burn_deduction)).where(Score.is_farm_account == False)
    ) or 0
    total_penalty = db.scalar(
        base(func.sum(Score.merits_penalty_deduction)).where(Score.is_farm_account == False)
    ) or 0

    net_merits = db.scalars(
        select(Score.merits_effective)
        .where(Score.season_id == season_id)
        .where(Score.snapshot_id == snapshot_id)
        .where(Score.is_farm_account == False)
    ).all()
    net_merits = [m for m in net_merits if m is not None]
    median_merits_net = int(statistics.median(net_merits)) if net_merits else 0
    mean_merits_net = int(statistics.mean(net_merits)) if net_merits else 0

    mp_ratios = db.scalars(
        select(Score.mp_ratio)
        .where(Score.season_id == season_id)
        .where(Score.snapshot_id == snapshot_id)
        .where(Score.is_farm_account == False)
    ).all()
    median_mp = float(statistics.median(mp_ratios)) if mp_ratios else 0.0
    stddev_mp = float(statistics.stdev(mp_ratios)) if len(mp_ratios) > 1 else 0.0

    return {
        "count_scored": count_scored,
        "count_farm": count_farm,
        "total_merits": int(total_merits),
        "total_merits_short": format_number_short(int(total_merits)),
        "total_merits_gross": int(total_merits),
        "total_merits_gross_short": format_number_short(int(total_merits)),
        "total_merits_net": int(total_merits_net),
        "total_merits_net_short": format_number_short(int(total_merits_net)),
        "total_power": int(total_power),
        "total_power_short": format_number_short(int(total_power)),
        "total_farming": int(total_farming),
        "total_farming_short": format_number_short(int(total_farming)),
        "total_burn": int(total_burn),
        "total_burn_short": format_number_short(int(total_burn)),
        "total_penalty": int(total_penalty),
        "total_penalty_short": format_number_short(int(total_penalty)),
        "median_merits_net": median_merits_net,
        "median_merits_net_short": format_number_short(median_merits_net),
        "mean_merits_net": mean_merits_net,
        "mean_merits_net_short": format_number_short(mean_merits_net),
        "median_mp": median_mp,
        "stddev_mp": stddev_mp,
        "mp_avg": float(mp_avg) if mp_avg is not None else 0.0,
        "median_power": median_power,
        "median_power_short": format_number_short(median_power),
    }


def get_season_history(db: Session) -> list[dict]:
    """Aggregate stats for every scored season, for cross-season comparison.
    Filters by each season's cumulative snapshot to avoid accumulated score dupes.
    """
    scored_ids = db.execute(
        select(Score.season_id).distinct()
    ).scalars().all()
    if not scored_ids:
        return []

    seasons = db.execute(
        select(Season)
        .where(Season.id.in_(scored_ids))
        .order_by(Season.is_active.desc(), Season.start_date.desc())
    ).scalars().all()

    history: list[dict] = []
    for s in seasons:
        snap = db.execute(
            select(Snapshot)
            .where(Snapshot.season_id == s.id)
            .where(Snapshot.date_start == s.start_date)
            .where(Snapshot.date_end > Snapshot.date_start)
            .order_by(Snapshot.date_end.desc())
            .limit(1)
        ).scalar_one_or_none()
        if snap is None:
            continue

        stats = get_dashboard_stats(db, s.id, snap.id)
        history.append({
            "id": s.id,
            "name": s.name,
            "is_active": s.is_active,
            "start_date": s.start_date,
            "end_date": s.end_date,
            "count_scored": stats["count_scored"],
            "total_power_short": stats["total_power_short"],
            "total_merits_gross_short": stats["total_merits_gross_short"],
            "total_merits_net_short": stats["total_merits_net_short"],
            "total_farming_short": stats["total_farming_short"],
            "total_burn_short": stats["total_burn_short"],
            "mp_avg": stats["mp_avg"],
            "median_mp": stats["median_mp"],
            "stddev_mp": stats["stddev_mp"],
        })
    return history


def get_missing_count(
    db: Session, season: Season, current_snapshot_id: int
) -> int:
    if season.start_snapshot_id is None:
        return 0
    current_chars = select(Stat.character_id).where(
        Stat.snapshot_id == current_snapshot_id
    )
    return (
        db.scalar(
            select(func.count(Stat.id))
            .where(Stat.snapshot_id == season.start_snapshot_id)
            .where(Stat.character_id.not_in(current_chars))
        )
        or 0
    )


# --- Lists ---------------------------------------------------------------
def get_top_performers(
    db: Session, season_id: int, snapshot_id: int, limit: int = 15
) -> list[dict]:
    """Top N non-farm members by M/P%. Joined with Member + Stat for the
    snapshot so the template has every metric available (not just the
    three used in the M/P% formula).
    """
    rows = db.execute(
        select(Score, Member, Stat)
        .join(Member, Score.character_id == Member.character_id)
        .join(
            Stat,
            and_(
                Stat.character_id == Score.character_id,
                Stat.snapshot_id == Score.snapshot_id,
            ),
        )
        .where(Score.season_id == season_id)
        .where(Score.snapshot_id == snapshot_id)
        .where(Score.is_farm_account == False)
        .order_by(Score.mp_ratio.desc())
        .limit(limit)
    ).all()

    return [_row_to_dict(score, member, stat) for score, member, stat in rows]


def get_reference_season_and_ratios(
    db: Session, current_season_id: int
) -> tuple[Optional[Season], dict[int, float]]:
    """Most recent closed season with scores (excluding current).
    Returns (season, {character_id: final_mp_ratio}) or (None, {})."""
    scored_ids = db.execute(
        select(Score.season_id).distinct().where(Score.season_id != current_season_id)
    ).scalars().all()
    if not scored_ids:
        return None, {}

    ref = db.execute(
        select(Season)
        .where(Season.id.in_(scored_ids))
        .where(Season.is_active == False)
        .order_by(Season.end_date.desc().nulls_last(), Season.start_date.desc())
        .limit(1)
    ).scalar_one_or_none()
    if ref is None:
        return None, {}

    final_snap = db.execute(
        select(Snapshot)
        .where(Snapshot.season_id == ref.id)
        .where(Snapshot.date_start == ref.start_date)
        .where(Snapshot.date_end > Snapshot.date_start)
        .order_by(Snapshot.date_end.desc())
        .limit(1)
    ).scalar_one_or_none()
    if final_snap is None:
        return None, {}

    rows = db.execute(
        select(Score.character_id, Score.mp_ratio)
        .where(Score.snapshot_id == final_snap.id)
        .where(Score.is_farm_account == False)
    ).all()
    return ref, {cid: mp for cid, mp in rows}


def _get_infantry_multiplier(db: Session) -> float:
    """Read scoring.infantry_multiplier from settings, default 1.0 (no bonus)."""
    from .models import Setting
    row = db.get(Setting, "scoring.infantry_multiplier")
    if row is None or not isinstance(row.value, dict):
        return 1.0
    v = row.value.get("v")
    return float(v) if isinstance(v, (int, float)) else 1.0


def _row_to_dict(score: Score, member: Member, stat: Stat, inf_mult: float = 1.0) -> dict:
    """Project every visible metric. `*_short` variants are the formatted
    "1.5M" strings; raw integers are also exposed for sorting or future use.
    """
    return {
        # Identity
        "name": member.current_name,
        "start_power": score.start_power,
        "start_power_short": format_number_short(score.start_power),
        "end_power": score.end_power,
        "end_power_short": format_number_short(score.end_power),
        "character_id": member.character_id,

        # Season power evolution
        "power_delta": (score.end_power or 0) - (score.start_power or 0),
        "power_delta_short": format_number_short((score.end_power or 0) - (score.start_power or 0)),
        "power_delta_pct": (
            (((score.end_power or 0) - (score.start_power or 0)) / score.start_power * 100.0)
            if score.start_power else None
        ),
        "trend": (
            "grow" if score.start_power and (((score.end_power or 0) - score.start_power) / score.start_power) > 0.05
            else ("burn" if score.start_power and (((score.end_power or 0) - score.start_power) / score.start_power) < -0.05
                  else "stagnant")
        ),

        # Scoring outputs
        "grade": score.grade or "—",
        "status": score.status or "—",
        "primary_role": score.primary_role,
        "mp_ratio": score.mp_ratio,
        "merits_farmed_deduction": score.merits_farmed_deduction or 0,
        "merits_farmed_deduction_short": format_number_short(score.merits_farmed_deduction or 0),
        "merits_effective": score.merits_effective if score.merits_effective is not None else score.merits_cumulative,
        "merits_effective_short": format_number_short(score.merits_effective if score.merits_effective is not None else score.merits_cumulative),

        # Power
        "power": stat.power,
        "power_short": format_number_short(stat.power),
        "peak_power": stat.peak_power or 0,
        "peak_power_short": format_number_short(stat.peak_power or 0),

        # Combat
        "deaths_t45": stat.deaths_t45,
        "deaths_t45_short": format_number_short(stat.deaths_t45),
        "destruction_time": stat.destruction_time,
        "destruction_time_short": format_number_short(stat.destruction_time),

        # Merits (total + breakdown)
        "merits_total": stat.merits_total,
        "merits_total_short": format_number_short(stat.merits_total),
        "merits_net": score.merits_effective or 0,
        "merits_net_short": format_number_short(score.merits_effective or 0),
        "merits_infantry": stat.merits_infantry,
        "merits_infantry_short": format_number_short(stat.merits_infantry),
        "merits_infantry_bonus": int((stat.merits_infantry or 0) * (inf_mult - 1.0)),
        "merits_infantry_bonus_short": format_number_short(int((stat.merits_infantry or 0) * (inf_mult - 1.0))),
        "merits_cavalry": stat.merits_cavalry,
        "merits_cavalry_short": format_number_short(stat.merits_cavalry),
        "merits_archers": stat.merits_archers,
        "merits_archers_short": format_number_short(stat.merits_archers),
        "merits_magic": stat.merits_magic,
        "merits_magic_short": format_number_short(stat.merits_magic),
        "merits_other": stat.merits_other,
        "merits_other_short": format_number_short(stat.merits_other),

        # Support
        "healing_t45": stat.healing_t45,
        "healing_t45_short": format_number_short(stat.healing_t45),

        # Economy
        "harvest": stat.harvest,
        "harvest_short": format_number_short(stat.harvest),
        "build_time": stat.build_time,
        "build_time_short": format_number_short(stat.build_time),

        # Alliance contribution
        "alliance_donations": stat.alliance_donations,
        "alliance_donations_short": format_number_short(stat.alliance_donations),
        "behemoth_victories": stat.behemoth_victories,
    }


# --- Helpers -------------------------------------------------------------
def list_daily_snapshots_for_season(db: Session, season_id: int) -> list[Snapshot]:
    """Daily snapshots (date_start == date_end) for a season, oldest first.
    Excludes the season's start_snapshot_id — that one is 'start', not 'daily'."""
    season = db.get(Season, season_id)
    start_snap_id = season.start_snapshot_id if season else None
    stmt = (
        select(Snapshot)
        .where(Snapshot.season_id == season_id)
        .where(Snapshot.date_start == Snapshot.date_end)
        .order_by(Snapshot.date_end.asc())
    )
    rows = db.execute(stmt).scalars().all()
    return [s for s in rows if s.id != start_snap_id]


def _short(v: int | float | None) -> str:
    return format_number_short(v or 0)


def get_roster_window(
    db: Session,
    season_id: int,
    from_date,
    to_date,
    *,
    search: Optional[str] = None,
    role: Optional[str] = None,
    include_ex_members: bool = False,
    sort: str = "merits_total",
    order: str = "desc",
) -> list[dict]:
    """Aggregate activity across daily snapshots in [from_date, to_date].
    Additive columns SUM'd; power/peak_power taken from the latest daily in the window.
    No grade/status/M-P%: these belong to season-cumulative context only.
    """
    _inf_mult = _get_infantry_multiplier(db)
    # Daily snapshot ids inside the window
    daily_ids = db.execute(
        select(Snapshot.id).where(
            and_(
                Snapshot.season_id == season_id,
                Snapshot.date_start == Snapshot.date_end,
                Snapshot.date_start >= from_date,
                Snapshot.date_end <= to_date,
            )
        )
    ).scalars().all()
    if not daily_ids:
        return []

    # Latest snapshot id in the window (for non-additive columns)
    latest_snap = db.scalar(
        select(Snapshot).where(Snapshot.id.in_(daily_ids))
        .order_by(Snapshot.date_end.desc()).limit(1)
    )

    # Aggregated additive stats per character
    agg_stmt = (
        select(
            Stat.character_id,
            func.sum(Stat.merits_total).label("merits_total"),
            func.sum(Stat.merits_infantry).label("merits_infantry"),
            func.sum(Stat.merits_cavalry).label("merits_cavalry"),
            func.sum(Stat.merits_archers).label("merits_archers"),
            func.sum(Stat.merits_magic).label("merits_magic"),
            func.sum(Stat.merits_other).label("merits_other"),
            func.sum(Stat.deaths_t45).label("deaths_t45"),
            func.sum(Stat.healing_t45).label("healing_t45"),
            func.sum(Stat.harvest).label("harvest"),
            func.sum(Stat.build_time).label("build_time"),
            func.sum(Stat.destruction_time).label("destruction_time"),
            func.sum(Stat.alliance_donations).label("alliance_donations"),
            func.sum(Stat.behemoth_victories).label("behemoth_victories"),
        )
        .where(Stat.snapshot_id.in_(daily_ids))
        .group_by(Stat.character_id)
    )

    # Latest-in-window power/peak per character
    latest_stmt = (
        select(Stat.character_id, Stat.power, Stat.peak_power)
        .where(Stat.snapshot_id == latest_snap.id)
    )
    latest_by_cid = {
        cid: (p, pp) for cid, p, pp in db.execute(latest_stmt).all()
    }

    # Join with Member for name + ex-member filter
    aggregates = db.execute(agg_stmt).all()

    rows: list[dict] = []
    for r in aggregates:
        member = db.get(Member, r.character_id)
        if member is None:
            continue
        if not include_ex_members and not member.in_alliance:
            continue
        if search:
            like = search.strip().lower()
            if like not in (member.current_name or "").lower() and like not in str(member.character_id):
                continue
        # Role filter uses the season's primary_role from Score if it exists,
        # otherwise skipped (window view has no grade context)
        p, pp = latest_by_cid.get(r.character_id, (None, None))
        rows.append({
            "character_id": r.character_id,
            "name": member.current_name,
            "grade": "—",
            "status": "—",
            "primary_role": None,
            "mp_ratio": None,
            "merits_total": r.merits_total or 0,
            "merits_total_short": _short(r.merits_total),
            "merits_net": r.merits_total or 0,
            "merits_net_short": _short(r.merits_total),
            "merits_farmed_deduction": 0,
            "merits_farmed_deduction_short": _short(0),
            "merits_infantry": r.merits_infantry or 0,
            "merits_infantry_short": _short(r.merits_infantry),
            "merits_infantry_bonus": int((r.merits_infantry or 0) * (_inf_mult - 1.0)),
            "merits_infantry_bonus_short": _short(int((r.merits_infantry or 0) * (_inf_mult - 1.0))),
            "merits_cavalry": r.merits_cavalry or 0,
            "merits_cavalry_short": _short(r.merits_cavalry),
            "merits_archers": r.merits_archers or 0,
            "merits_archers_short": _short(r.merits_archers),
            "merits_magic": r.merits_magic or 0,
            "merits_magic_short": _short(r.merits_magic),
            "merits_other": r.merits_other or 0,
            "merits_other_short": _short(r.merits_other),
            "deaths_t45": r.deaths_t45 or 0,
            "deaths_t45_short": _short(r.deaths_t45),
            "healing_t45": r.healing_t45 or 0,
            "healing_t45_short": _short(r.healing_t45),
            "harvest": r.harvest or 0,
            "harvest_short": _short(r.harvest),
            "build_time": r.build_time or 0,
            "build_time_short": _short(r.build_time),
            "destruction_time": r.destruction_time or 0,
            "destruction_time_short": _short(r.destruction_time),
            "alliance_donations": r.alliance_donations or 0,
            "alliance_donations_short": _short(r.alliance_donations),
            "behemoth_victories": r.behemoth_victories or 0,
            "power": p or 0,
            "power_short": _short(p),
            "peak_power": pp or 0,
            "peak_power_short": _short(pp),
            "start_power": 0,
            "start_power_short": "—",
            "end_power": p or 0,
            "end_power_short": _short(p),
        })

    # Sort
    sort_map = {
        "name": lambda r: (r["name"] or "").lower(),
        "merits_total": lambda r: r["merits_total"],
        "merits_net": lambda r: r["merits_net"],
        "deaths": lambda r: r["deaths_t45"],
        "healing": lambda r: r["healing_t45"],
        "power": lambda r: r["power"],
        "peak_power": lambda r: r["peak_power"],
        "behemoth": lambda r: r["behemoth_victories"],
        "harvest": lambda r: r["harvest"],
        "donations": lambda r: r["alliance_donations"],
        "build_time": lambda r: r["build_time"],
        "destruction": lambda r: r["destruction_time"],
        "merits_infantry": lambda r: r["merits_infantry"],
        "merits_cavalry": lambda r: r["merits_cavalry"],
        "merits_archers": lambda r: r["merits_archers"],
        "merits_magic": lambda r: r["merits_magic"],
        "merits_other": lambda r: r["merits_other"],
    }
    key_fn = sort_map.get(sort, sort_map["merits_total"])
    rows.sort(key=key_fn, reverse=(order.lower() != "asc"))
    return rows


def compute_season_progress(season: Season) -> dict:
    today = date.today()
    start = season.start_date
    days_elapsed = max(1, (today - start).days + 1)
    # Cap day_current to end_date for closed/archived seasons.
    if season.end_date and today > season.end_date:
        days_elapsed = (season.end_date - start).days + 1

    result = {
        "day_current": days_elapsed,
        "start_date": start.strftime("%Y-%m-%d"),
        "day_total": None,
        "days_remaining": None,
        "end_date": None,
        "progress_pct": None,
    }

    if season.end_date:
        days_total = (season.end_date - start).days + 1
        days_remaining = max(0, (season.end_date - today).days)
        result.update(
            {
                "day_total": days_total,
                "days_remaining": days_remaining,
                "end_date": season.end_date.strftime("%Y-%m-%d"),
                "progress_pct": min(100, int(100 * days_elapsed / days_total)),
            }
        )

    return result


def format_number_short(n: Optional[int]) -> str:
    """1_523_400 -> '1.5M'. None or 0 -> '0' / '—'."""
    if n is None:
        return "—"
    if n == 0:
        return "0"
    if n >= 1_000_000_000:
        return f"{n / 1_000_000_000:.1f}B"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


# --- Full roster (Excel-like view) ----------------------------------------
ROSTER_SORTABLE_COLUMNS: dict[str, object] = {
    # Map URL param -> SQL column. Whitelist for safety.
    "name": Member.current_name,
    "grade": Score.grade,
    "primary_role": Score.primary_role,
    "mp": Score.mp_ratio,
    "deduction": Score.merits_farmed_deduction,
    "merits_total": Stat.merits_total,
    "merits_net": Score.merits_effective,
    "power": Stat.power,
    "start_power": Score.start_power,
    "peak_power": Stat.peak_power,
    "deaths": Stat.deaths_t45,
    "healing": Stat.healing_t45,
    "destruction": Stat.destruction_time,
    "build_time": Stat.build_time,
    "behemoth": Stat.behemoth_victories,
    "harvest": Stat.harvest,
    "donations": Stat.alliance_donations,
    "merits_infantry": Stat.merits_infantry,
    "merits_cavalry": Stat.merits_cavalry,
    "merits_archers": Stat.merits_archers,
    "merits_magic": Stat.merits_magic,
    "merits_other": Stat.merits_other,
}


def get_full_roster(
    db: Session,
    season_id: int,
    snapshot_id: int,
    *,
    search: Optional[str] = None,
    grade: Optional[str] = None,
    role: Optional[str] = None,
    status: Optional[str] = None,
    include_farms: bool = False,
    include_ex_members: bool = False,
    sort: str = "mp",
    order: str = "desc",
    ref_ratios: Optional[dict[int, float]] = None,
    grades: Optional[list[str]] = None,
    power_min: Optional[int] = None,
    power_max: Optional[int] = None,
    no_site_account: bool = False,
    trend: Optional[str] = None,
) -> list[dict]:
    """Full roster query with search/filter/sort. Returns every member with
    a score for the given snapshot.

    - `search`: case-insensitive substring match on Member.current_name
    - `grade`: filter to a specific grade ('S'/'A'/'B'/'C'/'D'); None = all
    - `include_farms`: include farm accounts (default: exclude)
    - `sort` / `order`: column key from ROSTER_SORTABLE_COLUMNS + asc/desc
    """
    stmt = (
        select(Score, Member, Stat)
        .join(Member, Score.character_id == Member.character_id)
        .join(
            Stat,
            and_(
                Stat.character_id == Score.character_id,
                Stat.snapshot_id == Score.snapshot_id,
            ),
        )
        .where(Score.season_id == season_id)
        .where(Score.snapshot_id == snapshot_id)
    )

    if not include_farms:
        stmt = stmt.where(Score.is_farm_account == False)


    if not include_ex_members:
        stmt = stmt.where(Member.in_alliance == True)

    if search:
        like = f"%{search.strip()}%"
        # search matches name OR character_id
        if search.strip().isdigit():
            stmt = stmt.where(
                (Member.current_name.ilike(like))
                | (Member.character_id == int(search.strip()))
            )
        else:
            stmt = stmt.where(Member.current_name.ilike(like))

    if grade and grade.upper() in ("S", "A", "B", "C", "D"):
        stmt = stmt.where(Score.grade == grade.upper())

    if grades:
        cleaned = [g.upper() for g in grades if g and g.upper() in ("S", "A", "B", "C", "D")]
        if cleaned:
            stmt = stmt.where(Score.grade.in_(cleaned))

    if power_min is not None:
        stmt = stmt.where(Stat.power >= power_min)
    if power_max is not None:
        stmt = stmt.where(Stat.power <= power_max)

    if no_site_account:
        from .models import User as _User
        linked = select(_User.character_id).where(_User.character_id.is_not(None))
        stmt = stmt.where(Member.character_id.not_in(linked))

    if role and role.lower() in ("infantry", "cavalry", "archers", "magic", "other"):
        stmt = stmt.where(Score.primary_role == role.lower())

    if status and status.upper() in ("KEEP", "WATCH", "EXPEL"):
        stmt = stmt.where(Score.status == status.upper())

    sort_col = ROSTER_SORTABLE_COLUMNS.get(sort, Score.mp_ratio)
    if order.lower() == "asc":
        stmt = stmt.order_by(sort_col.asc().nulls_last())
    else:
        stmt = stmt.order_by(sort_col.desc().nulls_last())

    rows = db.execute(stmt).all()
    inf_mult = _get_infantry_multiplier(db)
    enriched = [_row_to_dict(score, member, stat, inf_mult) for score, member, stat in rows]

    if trend in ("grow", "stagnant", "burn"):
        enriched = [r for r in enriched if r.get("trend") == trend]

    if sort == "power_delta":
        reverse = order.lower() != "asc"
        enriched.sort(key=lambda r: r.get("power_delta") or 0, reverse=reverse)

    if ref_ratios is not None:
        for r in enriched:
            cid = r["character_id"]
            current = r["mp_ratio"]
            ref_mp = ref_ratios.get(cid)
            if ref_mp is None:
                r["mp_delta_pp"] = None
                r["ref_status"] = "NEW"
            elif current is None:
                r["mp_delta_pp"] = None
                r["ref_status"] = "NO_MATCH"
            else:
                r["mp_delta_pp"] = current - ref_mp
                r["ref_status"] = "HAS_REF"

        if sort == "mp_delta":
            reverse = order.lower() != "asc"
            with_delta = [r for r in enriched if r.get("mp_delta_pp") is not None]
            without_delta = [r for r in enriched if r.get("mp_delta_pp") is None]
            with_delta.sort(key=lambda r: r["mp_delta_pp"], reverse=reverse)
            enriched = with_delta + without_delta

    return enriched


def count_total_roster(db: Session, season_id: int, snapshot_id: int) -> int:
    """Total scored members (non-farm) for the snapshot."""
    return (
        db.scalar(
            select(func.count(Score.id))
            .where(Score.season_id == season_id)
            .where(Score.snapshot_id == snapshot_id)
            .where(Score.is_farm_account == False)
        )
        or 0
    )


# --- Farm accounts -------------------------------------------------------
def count_farms(db: Session, season_id: int, snapshot_id: int) -> int:
    return (
        db.scalar(
            select(func.count(Score.id))
            .where(Score.season_id == season_id)
            .where(Score.snapshot_id == snapshot_id)
            .where(Score.is_farm_account == True)
        )
        or 0
    )


FARMS_SORTABLE_COLUMNS: dict[str, object] = {
    "name": Member.current_name,
    "start_power": Score.start_power,
    "power": Stat.power,
    "behemoth": Stat.behemoth_victories,
    "donations": Stat.alliance_donations,
}


def get_farm_accounts(
    db: Session,
    season_id: int,
    snapshot_id: int,
    *,
    search: Optional[str] = None,
    sort: str = "start_power",
    order: str = "desc",
) -> list[dict]:
    """All farm accounts for the snapshot, with name search and sortable columns."""
    stmt = (
        select(Score, Member, Stat)
        .join(Member, Score.character_id == Member.character_id)
        .join(
            Stat,
            and_(
                Stat.character_id == Score.character_id,
                Stat.snapshot_id == Score.snapshot_id,
            ),
        )
        .where(Score.season_id == season_id)
        .where(Score.snapshot_id == snapshot_id)
        .where(Score.is_farm_account == True)
    )

    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(Member.current_name.ilike(like))

    sort_col = FARMS_SORTABLE_COLUMNS.get(sort, Score.start_power)
    if order.lower() == "asc":
        stmt = stmt.order_by(sort_col.asc().nulls_last())
    else:
        stmt = stmt.order_by(sort_col.desc().nulls_last())

    rows = db.execute(stmt).all()
    return [_row_to_dict(score, member, stat) for score, member, stat in rows]


# --- Top of the Vanguard (all S graders) ---------------------------------
def get_top_grade_s(
    db: Session, season_id: int, snapshot_id: int
) -> list[dict]:
    """All S-grade non-farm members for the snapshot, ordered by M/P% desc.

    Replaces the fixed-N top performers list on the dashboard: 'Top of the
    Vanguard' now means the elite tier (S grade), whatever its size is.
    """
    rows = db.execute(
        select(Score, Member, Stat)
        .join(Member, Score.character_id == Member.character_id)
        .join(
            Stat,
            and_(
                Stat.character_id == Score.character_id,
                Stat.snapshot_id == Score.snapshot_id,
            ),
        )
        .where(Score.season_id == season_id)
        .where(Score.snapshot_id == snapshot_id)
        .where(Score.is_farm_account == False)
        .where(Score.grade == "S")
        .order_by(Score.mp_ratio.desc())
    ).all()

    return [_row_to_dict(score, member, stat) for score, member, stat in rows]


# --- Settings management -------------------------------------------------
EDITABLE_SETTINGS = [
    {
        "key": "scoring.threshold.s",
        "label": "Threshold S",
        "kind": "float",
        "suffix": "%",
        "description": "Minimum M/P% for grade S (the elite).",
    },
    {
        "key": "scoring.threshold.a",
        "label": "Threshold A",
        "kind": "float",
        "suffix": "%",
        "description": "Minimum M/P% for grade A.",
    },
    {
        "key": "scoring.threshold.b",
        "label": "Threshold B",
        "kind": "float",
        "suffix": "%",
        "description": "Minimum M/P% for grade B.",
    },
    {
        "key": "scoring.threshold.c",
        "label": "Threshold C",
        "kind": "float",
        "suffix": "%",
        "description": "Minimum M/P% for grade C. Below this is D.",
    },
    {
        "key": "scoring.farm_account_power_threshold",
        "label": "Farm cutoff (start power)",
        "kind": "int",
        "suffix": "",
        "description": "Accounts with start power ≤ this value are flagged as farms and excluded from scoring.",
    },
    {
        "key": "scoring.infantry_multiplier",
        "label": "Infantry merits multiplier",
        "kind": "float",
        "suffix": "×",
        "description": "Multiplier applied to infantry-generated merits. 1.0 = no bonus, 1.5 = +50%. Compensates for infantry's structural disadvantage.",
    },
]


def load_editable_settings(db: Session) -> list[dict]:
    """Read the editable settings + their current value from the DB."""
    from .models import Setting
    out = []
    for spec in EDITABLE_SETTINGS:
        row = db.get(Setting, spec["key"])
        value = None
        if row is not None and isinstance(row.value, dict):
            value = row.value.get("v")
        out.append({**spec, "current": value})
    return out



# --- Player notes -------------------------------------------------------
def get_character_ids_with_discord(db: Session) -> set[int]:
    """Return the set of character_ids whose linked user has a discord_id."""
    from .models import User
    rows = db.execute(
        select(User.character_id).where(
            User.discord_id.isnot(None),
            User.character_id.isnot(None),
        )
    ).all()
    return {r[0] for r in rows if r[0] is not None}


def get_character_ids_with_notes(db: Session) -> set[int]:
    """Return the set of character_ids that have at least one staff note.
    Used to render the 📝 badge on Roster and Dashboard for staff users."""
    from .models import PlayerNote
    rows = db.scalars(select(PlayerNote.character_id).distinct()).all()
    return set(rows)



# --- Burns --------------------------------------------------------------
def get_character_ids_burned_this_season(db: Session, season_id: int) -> dict[int, int]:
    """Return {character_id: burn_count} for the given season.
    Used to render the 🔥 badge on Roster."""
    from .models import Burn
    from sqlalchemy import func as _f
    rows = db.execute(
        select(Burn.character_id, _f.count(Burn.id))
        .where(Burn.season_id == season_id)
        .group_by(Burn.character_id)
    ).all()
    return {char_id: count for char_id, count in rows}


def get_character_ids_penalized_this_season(db: Session, season_id: int) -> dict[int, int]:
    """Return {character_id: penalty_count} for the given season.
    Used to render the penalty badge on Roster."""
    from .models import Penalty
    from sqlalchemy import func as _f
    rows = db.execute(
        select(Penalty.character_id, _f.count(Penalty.id))
        .where(Penalty.season_id == season_id)
        .group_by(Penalty.character_id)
    ).all()
    return {char_id: count for char_id, count in rows}


def get_burns_for_character(db: Session, character_id: int, season_id: int | None = None) -> list:
    """Return burns for a character, optionally filtered by season."""
    from .models import Burn
    stmt = select(Burn).where(Burn.character_id == character_id)
    if season_id is not None:
        stmt = stmt.where(Burn.season_id == season_id)
    return list(db.scalars(stmt.order_by(Burn.burn_date.desc(), Burn.recorded_at.desc())).all())


# ============================================================================
# ALLIANCE EVENTS
# ============================================================================

from sqlalchemy import delete as sa_delete
from .models import Event, EventParticipation

EVENT_TYPES = [
    ("mobilization", "Mobilisation"),
    ("war_threshold", "Seuil de la Guerre"),
    ("other", "Autre"),
]
EVENT_TYPE_LABELS = dict(EVENT_TYPES)


def list_alliance_members(db: Session) -> list[dict]:
    """All in-alliance members, id + name, ordered by name."""
    stmt = (
        select(Member.character_id, Member.current_name)
        .where(Member.in_alliance == True)  # noqa: E712
        .order_by(Member.current_name.asc())
    )
    return [{"character_id": cid, "name": name} for cid, name in db.execute(stmt).all()]


def list_events_for_season(db: Session, season_id: int) -> list[dict]:
    stmt = (
        select(
            Event,
            func.count(EventParticipation.id).label("participant_count"),
            func.coalesce(func.sum(EventParticipation.points), 0).label("total_points"),
        )
        .outerjoin(EventParticipation, EventParticipation.event_id == Event.id)
        .where(Event.season_id == season_id)
        .group_by(Event.id)
        .order_by(Event.date_start.desc(), Event.id.desc())
    )
    return [
        {"event": e, "participant_count": pc, "total_points": tp}
        for e, pc, tp in db.execute(stmt).all()
    ]


def get_event(db: Session, event_id: int) -> Optional[Event]:
    return db.get(Event, event_id)


def get_event_participations_ranked(db: Session, event_id: int) -> list[dict]:
    rank_expr = func.rank().over(
        partition_by=EventParticipation.event_id,
        order_by=EventParticipation.points.desc(),
    ).label("rank")
    stmt = (
        select(
            EventParticipation.character_id,
            Member.current_name,
            EventParticipation.points,
            EventParticipation.notes,
            rank_expr,
        )
        .join(Member, Member.character_id == EventParticipation.character_id)
        .where(EventParticipation.event_id == event_id, EventParticipation.is_eligible == True)  # noqa: E712
        .order_by(EventParticipation.points.desc(), Member.current_name.asc())
    )
    return [
        {"character_id": cid, "name": name, "points": pts, "notes": n, "rank": r}
        for cid, name, pts, n, r in db.execute(stmt).all()
    ]


def upsert_event_participations(
    db: Session, event_id: int, rows: list[tuple[int, int, Optional[str]]]
) -> tuple[int, int, int]:
    """rows: (character_id, points, notes). Returns (inserted, updated, skipped)."""
    known = set(db.scalars(select(Member.character_id)).all())
    existing = {
        p.character_id: p
        for p in db.scalars(
            select(EventParticipation).where(EventParticipation.event_id == event_id)
        )
    }
    inserted = updated = skipped = 0
    for character_id, points, notes in rows:
        if character_id not in known:
            skipped += 1
            continue
        if character_id in existing:
            p = existing[character_id]
            changed = False
            if p.points != points:
                p.points = points; changed = True
            if notes and p.notes != notes:
                p.notes = notes; changed = True
            if not p.is_eligible:
                p.is_eligible = True; changed = True
            if changed:
                updated += 1
        else:
            db.add(EventParticipation(
                event_id=event_id, character_id=character_id,
                points=points, notes=notes, is_eligible=True,
            ))
            inserted += 1
    db.commit()
    return inserted, updated, skipped


def delete_event(db: Session, event_id: int) -> bool:
    ev = db.get(Event, event_id)
    if not ev:
        return False
    db.delete(ev)
    db.commit()
    return True


def get_player_event_history(db: Session, character_id: int) -> list[dict]:
    rank_expr = func.rank().over(
        partition_by=EventParticipation.event_id,
        order_by=EventParticipation.points.desc(),
    ).label("rank")
    inner = (
        select(
            EventParticipation.event_id,
            EventParticipation.character_id,
            EventParticipation.points,
            rank_expr,
        )
        .where(EventParticipation.is_eligible == True)  # noqa: E712
        .subquery()
    )
    stmt = (
        select(
            Event.id, Event.name, Event.date_start, Event.date_end, Event.season_id,
            inner.c.points, inner.c.rank,
        )
        .join(inner, inner.c.event_id == Event.id)
        .where(inner.c.character_id == character_id)
        .order_by(Event.date_start.desc())
    )
    return [
        {"event_id": eid, "name": n, "date_start": ds, "date_end": de,
         "season_id": sid, "points": pt, "rank": r}
        for eid, n, ds, de, sid, pt, r in db.execute(stmt).all()
    ]


def list_scored_non_farms(db: Session, season_id: int) -> list[dict]:
    """All in-alliance members flagged non-farm in latest scoring for the season."""
    latest_snap = db.scalar(
        select(Score.snapshot_id)
        .where(Score.season_id == season_id)
        .order_by(Score.snapshot_id.desc())
        .limit(1)
    )
    if latest_snap is None:
        # Fallback : pas de scoring, on prend tous les in_alliance
        stmt = (
            select(Member.character_id, Member.current_name)
            .where(Member.in_alliance == True)  # noqa: E712
            .order_by(Member.current_name.asc())
        )
        return [{"character_id": cid, "name": n} for cid, n in db.execute(stmt).all()]
    stmt = (
        select(Member.character_id, Member.current_name)
        .join(Score, Score.character_id == Member.character_id)
        .where(
            Score.snapshot_id == latest_snap,
            Score.is_farm_account == False,  # noqa: E712
            Member.in_alliance == True,  # noqa: E712
        )
        .order_by(Member.current_name.asc())
    )
    return [{"character_id": cid, "name": n} for cid, n in db.execute(stmt).all()]


def prefill_event_eligibility(db: Session, event_id: int, season_id: int) -> int:
    """Called at event creation: insert one participation per non-farm, is_eligible=False, points=0.
    Staff will then check the actual participants. Returns count inserted."""
    existing = set(db.scalars(
        select(EventParticipation.character_id).where(EventParticipation.event_id == event_id)
    ).all())
    candidates = list_scored_non_farms(db, season_id)
    inserted = 0
    for m in candidates:
        if m["character_id"] in existing:
            continue
        db.add(EventParticipation(
            event_id=event_id,
            character_id=m["character_id"],
            points=0,
            is_eligible=False,
        ))
        inserted += 1
    db.commit()
    return inserted


def list_event_eligibility(db: Session, event_id: int) -> list[dict]:
    """All participations for the event with member name — used by the Manage modal.
    Includes non-eligible (unchecked) so the staff can flip them on."""
    stmt = (
        select(
            EventParticipation.character_id,
            Member.current_name,
            EventParticipation.is_eligible,
            EventParticipation.points,
        )
        .join(Member, Member.character_id == EventParticipation.character_id)
        .where(EventParticipation.event_id == event_id)
        .order_by(Member.current_name.asc())
    )
    return [
        {"character_id": cid, "name": n, "is_eligible": bool(e), "points": pts}
        for cid, n, e, pts in db.execute(stmt).all()
    ]


def set_event_eligibility(db: Session, event_id: int, eligible_ids: set[int]) -> tuple[int, int]:
    """Update eligibility for all participations of the event.
    eligible_ids = set of character_id to mark eligible=True. Others -> False.
    Returns (marked_eligible, marked_ineligible)."""
    parts = db.scalars(
        select(EventParticipation).where(EventParticipation.event_id == event_id)
    ).all()
    on = off = 0
    for p in parts:
        should_be = p.character_id in eligible_ids
        if p.is_eligible != should_be:
            p.is_eligible = should_be
            if should_be:
                on += 1
            else:
                off += 1
    db.commit()
    return on, off


def ensure_member_exists(db, character_id: int, name: str) -> bool:
    """Create a ghost Member (in_alliance=False) if the ID is unknown.
    Returns True if a new member was created.

    Uses the ORM (not a raw SQL INSERT) so the Python-side column
    defaults are applied — first_seen_at, last_seen_at
    are NOT NULL with no SQL default, so a raw INSERT
    that omits them fails with an IntegrityError.
    """
    if db.get(Member, character_id) is not None:
        return False
    db.add(Member(
        character_id=character_id,
        current_name=name.strip(),
        in_alliance=False,
    ))
    db.commit()
    return True


def add_manual_participation(db, event_id: int, character_id: int,
                             points: int, notes) -> str:
    """Upsert a participation with is_eligible=True. Returns 'created' or 'updated'."""
    from sqlalchemy import text
    existing = db.execute(
        text("SELECT id FROM event_participations "
             "WHERE event_id = :eid AND character_id = :cid"),
        {"eid": event_id, "cid": character_id},
    ).first()
    if existing:
        db.execute(
            text("UPDATE event_participations "
                 "SET points = :pts, notes = :notes, is_eligible = 1 "
                 "WHERE event_id = :eid AND character_id = :cid"),
            {"pts": points, "notes": notes, "eid": event_id, "cid": character_id},
        )
        db.commit()
        return "updated"
    db.execute(
        text("INSERT INTO event_participations "
             "(event_id, character_id, points, notes, is_eligible, recorded_at) "
             "VALUES (:eid, :cid, :pts, :notes, 1, CURRENT_TIMESTAMP)"),
        {"eid": event_id, "cid": character_id, "pts": points, "notes": notes},
    )
    db.commit()
    return "created"



def get_player_daily_merits(session, character_id: int, season_id: int) -> list[dict]:
    """Daily merit gains for a player, split into farming / war / burn.

    A day inside a farming window counts as farming, EXCEPT the portion
    covered by a staff-declared combat credit for that window, which is
    reclassified as war effort. The credit is capped at what the window
    actually removed for this player (same bound as
    scoring._load_combat_credits), then spread across the window's days in
    proportion to each day's merits. Burns are always deducted, on war days
    and farming days alike, so a day can show all three colours.
    """
    from .models import Burn, Penalty, SeasonFarmingWindow, Snapshot, Stat, CombatCredit
    from sqlalchemy import func as _f

    windows = session.execute(
        select(SeasonFarmingWindow)
        .where(SeasonFarmingWindow.season_id == season_id)
    ).scalars().all()

    def window_of(d):
        return next((w for w in windows if w.date_start <= d <= w.date_end), None)

    # Per-day burn total for this character
    burn_rows = session.execute(
        select(Burn.burn_date, _f.sum(Burn.merits_gained))
        .where(Burn.character_id == character_id)
        .where(Burn.season_id == season_id)
        .where(Burn.merits_gained.isnot(None))
        .group_by(Burn.burn_date)
    ).all()
    burn_by_day = {d.isoformat(): int(total or 0) for d, total in burn_rows}

    penalty_rows = session.execute(
        select(Penalty.penalty_date, Penalty.amount, Penalty.as_farming)
        .where(Penalty.character_id == character_id)
        .where(Penalty.season_id == season_id)
        .order_by(Penalty.penalty_date, Penalty.id)
    ).all()
    penalty_by_day = {}
    for _pd, _pamt, _pfarm in penalty_rows:
        penalty_by_day.setdefault(_pd.isoformat(), []).append((_pamt, bool(_pfarm)))

    # Daily merit rows for this character
    rows = session.execute(
        select(Snapshot.date_end, Stat.merits_total)
        .join(Stat, Stat.snapshot_id == Snapshot.id)
        .where(Stat.character_id == character_id)
        .where(Snapshot.season_id == season_id)
        .where(Snapshot.date_start == Snapshot.date_end)
        .order_by(Snapshot.date_end)
    ).all()

    # --- Combat credits: reclassify farming -> war inside windows ---
    # Same capping logic as scoring._load_combat_credits, but kept per window
    # so the effective credit can be spread across that window's farmed days.
    credit_rows = session.execute(
        select(CombatCredit)
        .where(CombatCredit.season_id == season_id)
        .where(CombatCredit.character_id == character_id)
    ).scalars().all()

    cum_snaps = session.execute(
        select(Snapshot)
        .where(Snapshot.season_id == season_id)
        .where(Snapshot.date_start != Snapshot.date_end)
        .order_by(Snapshot.date_end)
    ).scalars().all()

    def _merits_at(snap_id):
        v = session.execute(
            select(Stat.merits_total)
            .where(Stat.snapshot_id == snap_id)
            .where(Stat.character_id == character_id)
        ).scalar()
        return int(v or 0)

    effective_credit_by_window: dict[int, int] = {}
    for cr in credit_rows:
        w = session.get(SeasonFarmingWindow, cr.window_id)
        if w is None:
            continue
        upper = next((s for s in cum_snaps if s.date_end >= w.date_end), None)
        if upper is None:
            continue  # window not active yet -> deduction 0 -> credit capped to 0
        lower_candidates = [s for s in cum_snaps if s.date_end < w.date_start]
        lower_m = _merits_at(lower_candidates[-1].id) if lower_candidates else 0
        window_deduction = max(0, _merits_at(upper.id) - lower_m)
        effective = min(cr.merits_credited, window_deduction)
        if effective > 0:
            effective_credit_by_window[w.id] = (
                effective_credit_by_window.get(w.id, 0) + effective
            )

    # Gross farming per window = sum of this player's daily merits inside it
    gross_by_window: dict[int, int] = {}
    for r in rows:
        w = window_of(r.date_end)
        if w is not None:
            gross_by_window[w.id] = gross_by_window.get(w.id, 0) + int(r.merits_total or 0)

    out = []
    for r in rows:
        day = r.date_end.isoformat()
        total = int(r.merits_total or 0)
        burn_day = burn_by_day.get(day, 0)
        w = window_of(r.date_end)

        if w is None:
            # Outside any window: war effort, minus burn.
            burn = min(burn_day, total)
            war = total - burn
            farming = 0
        else:
            # Inside a window: farming, minus the credited (war) share spread
            # pro-rata over the window's farmed days, minus any burn.
            credit = effective_credit_by_window.get(w.id, 0)
            gross = gross_by_window.get(w.id, 0)
            war = 0
            if credit > 0 and gross > 0 and total > 0:
                war = min(round(credit * total / gross), total)
            burn = min(burn_day, total - war)
            farming = total - war - burn

        # --- Penalties: pull merits off war effort (destroyed=red, reclassified=farming) ---
        pen_red = 0
        pen_farm = 0
        avail = war
        for _pamt, _pfarm in penalty_by_day.get(day, []):
            take = avail if _pamt is None else min(int(_pamt), avail)
            if take <= 0:
                continue
            if _pfarm:
                farming += take
                pen_farm += take
            else:
                pen_red += take
            avail -= take
            if avail <= 0:
                break
        war = avail

        out.append({
            "date": day,
            "merits": total,
            "in_farming_window": w is not None,
            "burn_merits": burn,
            "farming_merits": farming,
            "war_merits": war,
            "penalty_merits": pen_red,
            "penalty_farming_merits": pen_farm,
            "penalty_total_merits": pen_red + pen_farm,
        })
    return out


def get_prev_next_character_ids(db, current_character_id: int) -> tuple[int | None, int | None]:
    """
    Return (prev_cid, next_cid) for the roster's default ordering.
    Reuses get_default_roster_ordering.
    """
    from sqlalchemy import select
    from .models import Season, Score

    active_season_id = db.execute(
        select(Season.id).where(Season.is_active == True)  # noqa: E712
    ).scalar_one_or_none()
    if active_season_id is None:
        return (None, None)

    latest_cum_snap_id = db.execute(
        select(Score.snapshot_id)
        .where(Score.season_id == active_season_id)
        .order_by(Score.snapshot_id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if latest_cum_snap_id is None:
        return (None, None)

    ordered = get_default_roster_ordering(db, active_season_id, latest_cum_snap_id)
    ids = [r.character_id for r in ordered]
    if current_character_id not in ids:
        return (None, None)
    i = ids.index(current_character_id)
    prev_cid = ids[i - 1] if i > 0 else None
    next_cid = ids[i + 1] if i < len(ids) - 1 else None
    return (prev_cid, next_cid)


def get_default_roster_ordering(db, season_id: int, snapshot_id: int) -> list:
    """
    Return ordered list of Score rows (with .character_id, .grade, .status, .mp_ratio)
    for the roster's default ordering:
      - in_alliance = True
      - status != 'FARM'
      - order by grade rank S=0..D=4 then mp_ratio DESC (NULLs last)
    """
    from sqlalchemy import select
    from .models import Score, Member

    rows = db.execute(
        select(Score.character_id, Score.grade, Score.status, Score.mp_ratio,
               Score.merits_cumulative, Score.merits_effective, Score.merits_farmed_deduction,
               Score.merits_burn_deduction, Score.start_power, Score.end_power,
               Score.primary_role)
        .join(Member, Member.character_id == Score.character_id)
        .where(Score.season_id == season_id)
        .where(Score.snapshot_id == snapshot_id)
        .where(Member.in_alliance == True)  # noqa: E712
        .where(Score.status != "FARM")
    ).all()

    grade_rank = {"S": 0, "A": 1, "B": 2, "C": 3, "D": 4}
    return sorted(
        rows,
        key=lambda r: (
            grade_rank.get(r.grade, 99),
            -(r.mp_ratio if r.mp_ratio is not None else -1.0),
        ),
    )


def get_event_rsvps(db: Session, event_id: int) -> dict:
    """Return {'yes': [{character_id, name, responded_at}], 'no': [...]}.
    Ordered by responded_at ascending. Missing member row -> name=None."""
    from .models import EventRsvp, Member
    stmt = (
        select(
            EventRsvp.character_id,
            EventRsvp.status,
            EventRsvp.responded_at,
            Member.current_name,
        )
        .join(Member, Member.character_id == EventRsvp.character_id, isouter=True)
        .where(EventRsvp.event_id == event_id)
        .order_by(EventRsvp.responded_at.asc())
    )
    yes, no = [], []
    for cid, status_val, responded_at, name in db.execute(stmt).all():
        row = {"character_id": cid, "name": name, "responded_at": responded_at}
        (yes if status_val == "yes" else no).append(row)
    return {"yes": yes, "no": no}


def get_recent_pull_runs(session, limit: int = 10):
    """Return the N most recent Farlight pull runs, newest first.

    Each row gets a `summary` attribute (parsed JSON dict, or None) so
    templates can read structured fields without a Jinja filter.
    """
    import json as _json
    from sqlalchemy import select as _select
    from .models import FarlightPullRun
    rows = session.execute(
        _select(FarlightPullRun)
        .order_by(FarlightPullRun.started_at.desc())
        .limit(limit)
    ).scalars().all()
    for r in rows:
        parsed = None
        if r.summary_json:
            try:
                parsed = _json.loads(r.summary_json)
            except (ValueError, TypeError):
                parsed = None
        # Attribute added at runtime; templates read run.summary
        r.summary = parsed
    return rows


def list_migration_kingdoms(db: Session) -> list[int]:
    """Return distinct other_kingdom values across all migrations, ordered asc."""
    rows = db.execute(
        select(Migration.other_kingdom).distinct().order_by(Migration.other_kingdom.asc())
    ).all()
    return [r[0] for r in rows if r[0] is not None]


def get_migrations(
    db: Session,
    search: Optional[str] = None,
    direction: Optional[str] = None,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    sort: Optional[str] = None,
    order: Optional[str] = None,
    kingdom: Optional[int] = None,
    power_min: Optional[int] = None,
    power_max: Optional[int] = None,
) -> tuple[list[dict], list[dict]]:
    """Return (incoming, outgoing) migration dicts.

    Filters:
    - search: matches name_at_migration (icontains) or character_id (exact).
    - direction: 'IN', 'OUT', or None for both.
    - date_from / date_to: inclusive date range on migration_date.
    - sort: column key ('name', 'power', 'other_kingdom', 'date', 'score').
    - order: 'asc' or 'desc' (default 'desc').
    """
    SORT_MAP = {
        "name": Migration.name_at_migration,
        "power": Migration.power_at_migration,
        "other_kingdom": Migration.other_kingdom,
        "date": Migration.migration_date,
        "score": Migration.migration_score,
    }
    col = SORT_MAP.get(sort or "")
    asc_order = (order or "desc").lower() == "asc"
    if col is not None:
        if asc_order:
            primary = col.asc().nullslast()
        else:
            primary = col.desc().nullslast()
        stmt = select(Migration).order_by(
            primary,
            Migration.migration_date.desc(),
        )
    else:
        stmt = select(Migration).order_by(
            Migration.migration_date.desc(),
            Migration.migration_score.desc().nullslast(),
        )

    if search:
        s = search.strip()
        conds = [Migration.name_at_migration.ilike(f"%{s}%")]
        if s.isdigit():
            conds.append(Migration.character_id == int(s))
        stmt = stmt.where(or_(*conds))
    if date_from:
        stmt = stmt.where(Migration.migration_date >= date_from)
    if date_to:
        stmt = stmt.where(Migration.migration_date <= date_to)
    if kingdom is not None:
        stmt = stmt.where(Migration.other_kingdom == kingdom)
    if power_min is not None:
        stmt = stmt.where(Migration.power_at_migration >= power_min)
    if power_max is not None:
        stmt = stmt.where(Migration.power_at_migration <= power_max)

    stmt_in = stmt.where(Migration.direction == "IN")
    stmt_out = stmt.where(Migration.direction == "OUT")

    if direction == "IN":
        rows_in = db.execute(stmt_in).scalars().all()
        rows_out = []
    elif direction == "OUT":
        rows_in = []
        rows_out = db.execute(stmt_out).scalars().all()
    else:
        rows_in = db.execute(stmt_in).scalars().all()
        rows_out = db.execute(stmt_out).scalars().all()

    def to_dict(m: Migration) -> dict:
        return {
            "character_id": m.character_id,
            "name": m.name_at_migration,
            "other_kingdom": m.other_kingdom,
            "migration_date": m.migration_date,
            "migration_score": m.migration_score,
            "power": m.power_at_migration,
        }
    return [to_dict(m) for m in rows_in], [to_dict(m) for m in rows_out]



def get_migration_waves(
    db: Session,
    min_count: int = 3,
    days_back: int = 30,
) -> list[dict]:
    """Detect coordinated migration bursts: (date, direction, kingdom)
    tuples with at least `min_count` migrations in the last `days_back` days.

    Returns dicts ordered by date desc, count desc:
      {date, direction, kingdom, count, total_power, sample_names}
    """
    from datetime import date as _date, timedelta

    cutoff = _date.today() - timedelta(days=days_back)

    grouped = db.execute(
        select(
            Migration.migration_date,
            Migration.direction,
            Migration.other_kingdom,
            func.count(Migration.id).label("n"),
            func.coalesce(func.sum(Migration.power_at_migration), 0).label("total_power"),
        )
        .where(Migration.migration_date >= cutoff)
        .group_by(
            Migration.migration_date,
            Migration.direction,
            Migration.other_kingdom,
        )
        .having(func.count(Migration.id) >= min_count)
        .order_by(
            Migration.migration_date.desc(),
            func.count(Migration.id).desc(),
        )
    ).all()

    waves: list[dict] = []
    for row in grouped:
        # Fetch 3 sample names for this wave
        samples = db.execute(
            select(Migration.name_at_migration)
            .where(
                Migration.migration_date == row.migration_date,
                Migration.direction == row.direction,
                Migration.other_kingdom == row.other_kingdom,
            )
            .order_by(Migration.power_at_migration.desc().nullslast())
            .limit(3)
        ).scalars().all()

        waves.append({
            "date": row.migration_date,
            "direction": row.direction,
            "kingdom": row.other_kingdom,
            "count": row.n,
            "total_power": row.total_power or 0,
            "sample_names": list(samples),
        })
    return waves
