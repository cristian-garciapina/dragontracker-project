"""
My Profile — the unified member profile.

Two surfaces:
  GET /my-profile        read-only VIEW (official stats + a clean summary of
                         what's filled). This is what everyone sees.
  GET /my-profile/edit   the owner's FILL mode (the forms). Own data only.

Official stats (M/P current/previous/delta, power, merits) are loaded exactly
like the /player page; nothing in the existing app is modified.

POST /my-profile/profile      gems + VIP level
POST /my-profile/troops       troop counts (Flying = T4-T5 only)
POST /my-profile/speedups     universal / training / building / research (days)
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, func
import json
from .models import WarpetRecommendedSkill
from sqlalchemy.orm import Session

from .auth import get_db, require_user
from .models import (
    Member, User, Score, Season, Stat,
    MemberProfile, MemberTroop, MemberSpeedup,
    HeroRef, MemberHero,
    ArtifactRef, MemberArtifact,
    DecorationRef, MemberDecoration,
    WarpetRef, WarpetBuild, WarpetSkillRef,
    Pairing,
)

router = APIRouter(tags=["my-profile"])

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
templates = Jinja2Templates(directory=TEMPLATES_DIR)

VIEW_TMPL = "profile/my_profile.html"
EDIT_TMPL = "profile/my_profile_edit.html"
HEROES_TMPL = "profile/my_profile_heroes.html"

HERO_CLASSES = ["infantry", "cavalry", "marksman", "mage", "others"]
HERO_CLASS_LABELS = {
    "infantry": "Infantry", "cavalry": "Cavalry", "marksman": "Marksman",
    "mage": "Mage", "others": "Others",
}
SKILL_MAX = 5
STAR_MAX = 6

TROOP_TYPES = ["infantry", "mage", "marksman", "cavalry", "flying"]
ALL_TIERS = [1, 2, 3, 4, 5]
FLYING_TIERS = [4, 5]  # Flying troops only exist at T4 and T5
SPEEDUP_KINDS = ["universal", "training", "building", "research"]
VIP_MAX = 15  # VIP 0..15, then SVIP above (modeled later)

ROLE_LABELS = {
    "infantry": "Infantry", "cavalry": "Cavalry", "archers": "Archers",
    "magic": "Mage", "other": "Other",
}


def tiers_for(troop_type: str) -> list[int]:
    return FLYING_TIERS if troop_type == "flying" else ALL_TIERS


def _slug(s: str | None) -> str:
    import re
    if not s:
        return ""
    s = s.strip().lower().replace("'", "").replace("’", "")
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")


def _fmt(n) -> str:
    if n is None:
        return "—"
    return f"{n:,}".replace(",", " ")


def _dhm(days) -> tuple[int, int, int]:
    """Decompose a (fractional) day count into (days, hours, minutes)."""
    total_min = round((days or 0) * 1440)
    return total_min // 1440, (total_min % 1440) // 60, total_min % 60


def _dhm_str(days) -> str:
    d, h, m = _dhm(days)
    return f"{d}d {h}h {m}m"


def _load(user: User, db: Session):
    cid = user.character_id
    member = db.get(Member, cid) if cid else None
    profile = db.get(MemberProfile, cid) if cid else None

    troops = {ty: {ti: 0 for ti in tiers_for(ty)} for ty in TROOP_TYPES}
    speedups = {k: 0 for k in SPEEDUP_KINDS}
    latest_stat = None
    history: list[dict] = []
    if cid:
        for t in db.scalars(select(MemberTroop).where(MemberTroop.character_id == cid)):
            if t.troop_type in troops and t.tier in troops[t.troop_type]:
                troops[t.troop_type][t.tier] = t.count
        for s in db.scalars(select(MemberSpeedup).where(MemberSpeedup.character_id == cid)):
            if s.kind in speedups:
                speedups[s.kind] = s.days
        latest_stat = db.scalar(
            select(Stat).where(Stat.character_id == cid)
            .order_by(Stat.snapshot_id.desc()).limit(1)
        )
        rows = db.execute(
            select(Score, Season)
            .join(Season, Score.season_id == Season.id)
            .where(Score.character_id == cid)
            .order_by(Season.start_date.desc(), Score.computed_at.desc())
        ).all()
        seen: set[int] = set()
        for score, season in rows:
            if season.id in seen:
                continue
            seen.add(season.id)
            history.append({
                "mp": round(score.mp_ratio, 2),
                "grade": score.grade or "—",
                "season": season.name,
                "role": score.primary_role,
            })

    gems = profile.gems if profile else 0
    vip_level = profile.vip_level if profile else 0
    return member, gems, vip_level, troops, speedups, latest_stat, history


def _render(request: Request, user: User, db: Session, name: str = VIEW_TMPL,
            error: str | None = None, success: str | None = None):
    member, gems, vip_level, troops, speedups, latest_stat, history = _load(user, db)

    # Non-zero summaries for the read-only view.
    troops_filled = {
        ty: {ti: c for ti, c in row.items() if c}
        for ty, row in troops.items()
    }
    troops_filled = {ty: row for ty, row in troops_filled.items() if row}
    speedups_dhm = {k: _dhm(d) for k, d in speedups.items()}        # (d,h,m) for edit inputs
    speedups_filled = {k: _dhm_str(d) for k, d in speedups.items() if d}  # "Xj Yh Zm" for view
    total_troops = sum(c for row in troops.values() for c in row.values())

    current = history[0] if history else None
    previous = history[1] if len(history) > 1 else None
    delta = round(current["mp"] - previous["mp"], 2) if current and previous else None

    power = latest_stat.power if latest_stat else None
    merits = latest_stat.merits_total if latest_stat else None
    role_code = current["role"] if current else None

    cid = user.character_id
    heroes_by_class, heroes_overall, heroes_tracked, heroes_awakened = _heroes_summary(db, cid)
    artifacts_by_rarity, artifacts_overall, artifacts_tracked, artifacts_exemplars = _artifacts_summary(db, cid)
    decorations_by_rarity, decorations_overall, decorations_tracked, decorations_active = _decorations_summary(db, cid)
    decorations_active_list = _active_decorations(db, cid)
    warpet_sum = _warpet_summary(db, cid)
    pairings_sum = _pairings_summary(db, cid)
    buildings_sum = _buildings_summary(db, cid)
    research_sum = _research_summary(db, cid)

    return templates.TemplateResponse(
        request=request,
        name=name,
        context={
            "user": user,
            "member": member,
            "has_character": bool(user.character_id),
            # official (couche A)
            "current_mp": (f"{current['mp']:.2f}%" if current else "—"),
            "current_grade": (current["grade"] if current else "—"),
            "current_season": (current["season"] if current else None),
            "previous_mp": (f"{previous['mp']:.2f}%" if previous else "—"),
            "has_previous": bool(previous),
            "delta_fmt": (f"{delta:+.2f}%" if delta is not None else "—"),
            "delta_dir": ("up" if (delta or 0) > 0 else "down" if (delta or 0) < 0 else "flat"),
            "role_label": ROLE_LABELS.get(role_code, "—"),
            "power_fmt": _fmt(power),
            "merits_fmt": _fmt(merits),
            "has_official": bool(latest_stat or current),
            # declared (couche B)
            "gems": gems,
            "vip_level": vip_level,
            "troops": troops,
            "speedups": speedups,
            "speedups_dhm": speedups_dhm,
            "troops_filled": troops_filled,
            "speedups_filled": speedups_filled,
            "total_troops_fmt": _fmt(total_troops),
            "heroes_tracked": heroes_tracked,
            "heroes_awakened": heroes_awakened,
            "heroes_by_class": heroes_by_class,
            "heroes_overall": heroes_overall,
            "artifacts_by_rarity": artifacts_by_rarity,
            "artifacts_overall": artifacts_overall,
            "artifacts_tracked": artifacts_tracked,
            "artifacts_exemplars": artifacts_exemplars,
            "decorations_by_rarity": decorations_by_rarity,
            "decorations_overall": decorations_overall,
            "decorations_tracked": decorations_tracked,
            "decorations_active": decorations_active,
            "decorations_max_active": DECO_MAX_ACTIVE,
            "decorations_active_list": decorations_active_list,
            "warpet_sum": warpet_sum,
            "pairings_sum": pairings_sum,
            "buildings_sum": buildings_sum,
            "research_sum": research_sum,
            "has_declared": bool(troops_filled or speedups_filled or vip_level or heroes_tracked or artifacts_tracked or decorations_tracked or warpet_sum or pairings_sum or buildings_sum or research_sum),
            # form scaffolding
            "troop_types": TROOP_TYPES,
            "tiers": ALL_TIERS,
            "speedup_kinds": SPEEDUP_KINDS,
            "vip_max": VIP_MAX,
            "error": error,
            "success": success,
        },
    )


def _get_or_create_profile(db: Session, cid: int) -> MemberProfile:
    profile = db.get(MemberProfile, cid)
    if profile is None:
        profile = MemberProfile(character_id=cid, gems=0, vip_level=0)
        db.add(profile)
    return profile


@router.get("/my-profile", response_class=HTMLResponse)
async def my_profile_view(
    request: Request,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    return _render(request, user, db, name=VIEW_TMPL)


@router.get("/my-profile/edit", response_class=HTMLResponse)
async def my_profile_edit(
    request: Request,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    return _render(request, user, db, name=EDIT_TMPL)


@router.post("/my-profile/profile")
async def save_profile(
    request: Request,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    if not user.character_id:
        return _render(request, user, db, name=EDIT_TMPL, error="Link your character first.")
    form = await request.form()
    try:
        vip = int(form.get("vip_level") or 0)
    except ValueError:
        return _render(request, user, db, name=EDIT_TMPL, error="VIP must be a whole number.")
    if not (0 <= vip <= VIP_MAX):
        return _render(request, user, db, name=EDIT_TMPL, error=f"VIP level must be between 0 and {VIP_MAX}.")

    profile = _get_or_create_profile(db, user.character_id)
    profile.vip_level = vip
    db.commit()
    return _render(request, user, db, name=EDIT_TMPL, success="Identity saved.")


@router.post("/my-profile/troops")
async def save_troops(
    request: Request,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    if not user.character_id:
        return _render(request, user, db, name=EDIT_TMPL, error="Link your character first.")
    form = await request.form()

    parsed: dict[tuple[str, int], int] = {}
    for ty in TROOP_TYPES:
        for ti in tiers_for(ty):
            raw = form.get(f"t_{ty}_{ti}", "0")
            try:
                val = int(raw or 0)
            except ValueError:
                return _render(request, user, db, name=EDIT_TMPL,
                               error=f"Invalid number for {ty.capitalize()} T{ti}.")
            if val < 0:
                return _render(request, user, db, name=EDIT_TMPL,
                               error=f"{ty.capitalize()} T{ti} cannot be negative.")
            parsed[(ty, ti)] = val

    cid = user.character_id
    for (ty, ti), val in parsed.items():
        row = db.get(MemberTroop, (cid, ty, ti))
        if row is None:
            db.add(MemberTroop(character_id=cid, troop_type=ty, tier=ti, count=val))
        else:
            row.count = val
    db.commit()
    return _render(request, user, db, name=EDIT_TMPL, success="Troops saved.")


@router.post("/my-profile/speedups")
async def save_speedups(
    request: Request,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    if not user.character_id:
        return _render(request, user, db, name=EDIT_TMPL, error="Link your character first.")
    form = await request.form()

    parsed: dict[str, float] = {}
    for kind in SPEEDUP_KINDS:
        try:
            d = int(form.get(f"{kind}_d") or 0)
            h = int(form.get(f"{kind}_h") or 0)
            m = int(form.get(f"{kind}_m") or 0)
        except ValueError:
            return _render(request, user, db, name=EDIT_TMPL,
                           error=f"Invalid number for {kind.capitalize()} speedups.")
        if d < 0 or h < 0 or m < 0:
            return _render(request, user, db, name=EDIT_TMPL,
                           error=f"{kind.capitalize()} speedups cannot be negative.")
        # store as fractional days (column stays Float; no migration)
        parsed[kind] = d + h / 24 + m / 1440

    cid = user.character_id
    for kind, val in parsed.items():
        row = db.get(MemberSpeedup, (cid, kind))
        if row is None:
            db.add(MemberSpeedup(character_id=cid, kind=kind, days=val))
        else:
            row.days = val
    db.commit()
    return _render(request, user, db, name=EDIT_TMPL, success="Speedups saved.")


# ---------------------------------------------------------------------------
# Heroes — its own page (71 heroes grouped by class)
# ---------------------------------------------------------------------------
def _load_heroes(db: Session, cid: int | None):
    refs = db.scalars(select(HeroRef).order_by(HeroRef.id)).all()
    owned: dict[int, MemberHero] = {}
    if cid:
        for mh in db.scalars(select(MemberHero).where(MemberHero.character_id == cid)):
            owned[mh.hero_id] = mh

    groups = {c: [] for c in HERO_CLASSES}
    tracked = awakened = 0
    for r in refs:
        mh = owned.get(r.id)
        levels = [
            (mh.skill1 if mh else 0) or 0,
            (mh.skill2 if mh else 0) or 0,
            (mh.skill3 if mh else 0) or 0,
            (mh.skill4 if mh else 0) or 0,
        ]
        stars = (mh.stars if mh else 0) or 0
        awk = bool(mh.awakened) if mh else False
        if mh:
            tracked += 1
            if awk:
                awakened += 1
        cls = r.hero_class if r.hero_class in groups else "others"
        skills = [
            {"name": n or f"Skill {i}", "slug": _slug(n)}
            for i, n in enumerate([r.skill1, r.skill2, r.skill3, r.skill4], start=1)
        ]
        groups[cls].append({
            "id": r.id, "slug": r.slug, "name": r.name, "title": r.title or "",
            "rarity": r.rarity or "",
            "has_awaken": bool(r.has_awaken),
            "skills": skills,
            "awaken": {"name": r.awaken_name or "Awakening", "slug": _slug(r.awaken_name)},
            "levels": levels, "stars": stars, "awakened": awk,
        })
    ordered = [
        {"key": c, "label": HERO_CLASS_LABELS[c], "heroes": groups[c]}
        for c in HERO_CLASSES if groups[c]
    ]
    return ordered, tracked, awakened


def _render_heroes(request: Request, user: User, db: Session,
                   error: str | None = None, success: str | None = None):
    groups, tracked, awakened = _load_heroes(db, user.character_id)
    return templates.TemplateResponse(
        request=request,
        name=HEROES_TMPL,
        context={
            "user": user,
            "has_character": bool(user.character_id),
            "groups": groups,
            "tracked": tracked,
            "awakened_count": awakened,
            "skill_max": SKILL_MAX,
            "star_max": STAR_MAX,
            "error": error,
            "success": success,
        },
    )


@router.get("/my-profile/edit/heroes", response_class=HTMLResponse)
async def my_profile_heroes(
    request: Request,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    return _render_heroes(request, user, db)


@router.post("/my-profile/heroes")
async def save_heroes(
    request: Request,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    if not user.character_id:
        return _render_heroes(request, user, db, error="Link your character first.")
    form = await request.form()
    cid = user.character_id

    def clamp(v, lo, hi):
        try:
            return max(lo, min(hi, int(v)))
        except (TypeError, ValueError):
            return lo

    refs = db.scalars(select(HeroRef)).all()
    existing = {mh.hero_id: mh for mh in db.scalars(
        select(MemberHero).where(MemberHero.character_id == cid))}

    for r in refs:
        s = [clamp(form.get(f"h{r.id}_s{n}"), 0, SKILL_MAX) for n in (1, 2, 3, 4)]
        stars = clamp(form.get(f"h{r.id}_stars"), 0, STAR_MAX)
        awk = bool(r.has_awaken) and all(x == SKILL_MAX for x in s) \
            and (form.get(f"h{r.id}_awk") is not None)
        empty = (sum(s) == 0 and stars == 0 and not awk)

        row = existing.get(r.id)
        if empty:
            if row is not None:
                db.delete(row)
            continue
        if row is None:
            row = MemberHero(character_id=cid, hero_id=r.id)
            db.add(row)
        row.skill1, row.skill2, row.skill3, row.skill4 = s
        row.stars = stars
        row.awakened = awk

    db.commit()
    return _render_heroes(request, user, db, success="Heroes saved.")


# --- Heroes completeness (condensed profile block + read-only view) ---------
def _hero_has_points(h):
    return sum(h["levels"]) > 0 or h["stars"] > 0 or h["awakened"]


def _hero_is_max(h):
    return (all(l == SKILL_MAX for l in h["levels"]) and h["stars"] == STAR_MAX
            and (h["awakened"] or not h["has_awaken"]))


def _heroes_summary(db, cid):
    groups, tracked, awakened = _load_heroes(db, cid)
    out = []
    t_total = t_filled = t_maxed = 0
    for g in groups:
        total = len(g["heroes"])
        filled = sum(1 for h in g["heroes"] if _hero_has_points(h))
        maxed = sum(1 for h in g["heroes"] if _hero_is_max(h))
        pct = round(filled / total * 100) if total else 0
        out.append({"key": g["key"], "label": g["label"], "total": total,
                    "filled": filled, "maxed": maxed, "pct": pct})
        t_total += total; t_filled += filled; t_maxed += maxed
    overall = {"total": t_total, "filled": t_filled, "maxed": t_maxed,
               "pct": round(t_filled / t_total * 100) if t_total else 0}
    return out, overall, tracked, awakened


def _render_heroes_view(request, user, db):
    groups, tracked, awakened = _load_heroes(db, user.character_id)
    filled = []
    for g in groups:
        hs = [h for h in g["heroes"] if _hero_has_points(h)]
        for h in hs:
            h["maxed"] = _hero_is_max(h)
        if hs:
            filled.append({"key": g["key"], "label": g["label"], "heroes": hs})
    return templates.TemplateResponse(
        request=request,
        name="profile/my_profile_heroes_view.html",
        context={"user": user, "has_character": bool(user.character_id),
                 "groups": filled, "tracked": tracked, "awakened_count": awakened,
                 "skill_max": SKILL_MAX, "star_max": STAR_MAX},
    )


@router.get("/my-profile/heroes", response_class=HTMLResponse)
async def my_profile_heroes_view(request: Request,
                                 user: User = Depends(require_user),
                                 db: Session = Depends(get_db)):
    return _render_heroes_view(request, user, db)


# ---------------------------------------------------------------------------
# Artifacts — its own page (84 artifacts grouped by rarity)
# ---------------------------------------------------------------------------
ARTIFACTS_TMPL = "profile/my_profile_artifacts.html"
RARITY_ORDER = ["legendary", "epic", "elite", "uncommon"]
RARITY_LABELS = {"legendary": "Legendary", "epic": "Epic", "elite": "Elite", "uncommon": "Uncommon"}


def _load_artifacts(db, cid):
    refs = db.scalars(select(ArtifactRef).order_by(ArtifactRef.name)).all()
    owned = {}
    if cid:
        for ma in db.scalars(select(MemberArtifact).where(MemberArtifact.character_id == cid)):
            owned[ma.artifact_id] = ma
    groups = {r: [] for r in RARITY_ORDER}
    tracked = exemplars = 0
    for r in refs:
        ma = owned.get(r.id)
        level = (ma.level if ma else 0) or 0
        exemplar = bool(ma.exemplar) if ma else False
        if level > 0 or exemplar:
            tracked += 1
            if exemplar:
                exemplars += 1
        key = r.rarity if r.rarity in groups else "uncommon"
        groups[key].append({"id": r.id, "slug": r.slug, "name": r.name, "rarity": key,
                            "max_level": r.max_level or 5, "level": level, "exemplar": exemplar})
    ordered = [{"key": k, "label": RARITY_LABELS[k], "artifacts": groups[k]}
               for k in RARITY_ORDER if groups[k]]
    return ordered, tracked, exemplars


def _render_artifacts(request, user, db, error=None, success=None):
    groups, tracked, exemplars = _load_artifacts(db, user.character_id)
    return templates.TemplateResponse(request=request, name=ARTIFACTS_TMPL,
        context={"user": user, "has_character": bool(user.character_id),
                 "groups": groups, "tracked": tracked, "exemplars": exemplars,
                 "error": error, "success": success})


@router.get("/my-profile/edit/artifacts", response_class=HTMLResponse)
async def my_profile_artifacts_edit(request: Request, user: User = Depends(require_user),
                                    db: Session = Depends(get_db)):
    return _render_artifacts(request, user, db)


@router.post("/my-profile/artifacts")
async def save_artifacts(request: Request, user: User = Depends(require_user),
                         db: Session = Depends(get_db)):
    if not user.character_id:
        return _render_artifacts(request, user, db, error="Link your character first.")
    form = await request.form(); cid = user.character_id
    def clamp(v, lo, hi):
        try: return max(lo, min(hi, int(v)))
        except (TypeError, ValueError): return lo
    refs = db.scalars(select(ArtifactRef)).all()
    existing = {ma.artifact_id: ma for ma in db.scalars(
        select(MemberArtifact).where(MemberArtifact.character_id == cid))}
    for r in refs:
        level = clamp(form.get(f"a{r.id}_lvl"), 0, r.max_level or 5)
        exemplar = form.get(f"a{r.id}_ex") is not None
        row = existing.get(r.id)
        if level == 0 and not exemplar:
            if row is not None: db.delete(row)
            continue
        if row is None:
            row = MemberArtifact(character_id=cid, artifact_id=r.id); db.add(row)
        row.level = level; row.exemplar = exemplar
    db.commit()
    return _render_artifacts(request, user, db, success="Artifacts saved.")


# --- Artifacts completeness (condensed profile block + read-only view) -------
def _artifacts_summary(db, cid):
    groups, tracked, exemplars = _load_artifacts(db, cid)
    out = []
    t_total = t_filled = t_ex = 0
    for g in groups:
        total = len(g["artifacts"])
        filled = sum(1 for a in g["artifacts"] if a["level"] > 0 or a["exemplar"])
        ex = sum(1 for a in g["artifacts"] if a["exemplar"])
        pct = round(filled / total * 100) if total else 0
        out.append({"key": g["key"], "label": g["label"], "total": total,
                    "filled": filled, "exemplar": ex, "pct": pct})
        t_total += total; t_filled += filled; t_ex += ex
    overall = {"total": t_total, "filled": t_filled, "exemplar": t_ex,
               "pct": round(t_filled / t_total * 100) if t_total else 0}
    return out, overall, tracked, exemplars


def _render_artifacts_view(request, user, db):
    groups, tracked, exemplars = _load_artifacts(db, user.character_id)
    filled = []
    for g in groups:
        arts = [a for a in g["artifacts"] if a["level"] > 0 or a["exemplar"]]
        for a in arts:
            a["maxed"] = (a["level"] == a["max_level"] and a["level"] > 0)
        if arts:
            filled.append({"key": g["key"], "label": g["label"], "artifacts": arts})
    return templates.TemplateResponse(request=request,
        name="profile/my_profile_artifacts_view.html",
        context={"user": user, "has_character": bool(user.character_id),
                 "groups": filled, "tracked": tracked, "exemplars": exemplars})


@router.get("/my-profile/artifacts", response_class=HTMLResponse)
async def my_profile_artifacts_view(request: Request, user: User = Depends(require_user),
                                    db: Session = Depends(get_db)):
    return _render_artifacts_view(request, user, db)


# ---------------------------------------------------------------------------
# Decorations — own page (15 decorations grouped by rarity, max 5 active)
# ---------------------------------------------------------------------------
DECORATIONS_TMPL = "profile/my_profile_decorations.html"
DECO_RARITY_ORDER = ["legendary", "epic"]
DECO_RARITY_LABELS = {"legendary": "Legendary", "epic": "Epic"}
DECO_MAX_ACTIVE = 5


def _load_decorations(db, cid):
    refs = db.scalars(select(DecorationRef).order_by(DecorationRef.name)).all()
    owned = {}
    if cid:
        for md in db.scalars(select(MemberDecoration).where(MemberDecoration.character_id == cid)):
            owned[md.deco_id] = md
    groups = {r: [] for r in DECO_RARITY_ORDER}
    tracked = active = 0
    for r in refs:
        md = owned.get(r.id)
        level = (md.level if md else 0) or 0
        is_active = bool(md.active) if md else False
        if level > 0 or is_active:
            tracked += 1
        if is_active:
            active += 1
        key = r.rarity if r.rarity in groups else "epic"
        groups[key].append({"id": r.id, "slug": r.slug, "name": r.name,
                            "category": r.category or "", "rarity": key,
                            "max_level": r.max_level or 9, "level": level, "active": is_active})
    ordered = [{"key": k, "label": DECO_RARITY_LABELS[k], "decos": groups[k]}
               for k in DECO_RARITY_ORDER if groups[k]]
    return ordered, tracked, active


def _render_decorations(request, user, db, error=None, success=None):
    groups, tracked, active = _load_decorations(db, user.character_id)
    return templates.TemplateResponse(request=request, name=DECORATIONS_TMPL,
        context={"user": user, "has_character": bool(user.character_id),
                 "groups": groups, "tracked": tracked, "active": active,
                 "max_active": DECO_MAX_ACTIVE, "error": error, "success": success})


@router.get("/my-profile/edit/decorations", response_class=HTMLResponse)
async def my_profile_decorations_edit(request: Request, user: User = Depends(require_user),
                                      db: Session = Depends(get_db)):
    return _render_decorations(request, user, db)


@router.post("/my-profile/decorations")
async def save_decorations(request: Request, user: User = Depends(require_user),
                           db: Session = Depends(get_db)):
    if not user.character_id:
        return _render_decorations(request, user, db, error="Link your character first.")
    form = await request.form(); cid = user.character_id
    def clamp(v, lo, hi):
        try: return max(lo, min(hi, int(v)))
        except (TypeError, ValueError): return lo
    refs = db.scalars(select(DecorationRef)).all()
    existing = {md.deco_id: md for md in db.scalars(
        select(MemberDecoration).where(MemberDecoration.character_id == cid))}
    active_used = 0
    for r in refs:
        level = clamp(form.get(f"d{r.id}_lvl"), 0, r.max_level or 9)
        want = form.get(f"d{r.id}_active") is not None
        is_active = False
        if want and active_used < DECO_MAX_ACTIVE:
            is_active = True; active_used += 1
        row = existing.get(r.id)
        if level == 0 and not is_active:
            if row is not None: db.delete(row)
            continue
        if row is None:
            row = MemberDecoration(character_id=cid, deco_id=r.id); db.add(row)
        row.level = level; row.active = is_active
    db.commit()
    return _render_decorations(request, user, db, success="Decorations saved.")


# --- Decorations completeness (condensed profile block + read-only view) -----
def _decorations_summary(db, cid):
    groups, tracked, active = _load_decorations(db, cid)
    out = []
    t_total = t_filled = t_active = 0
    for g in groups:
        total = len(g["decos"])
        filled = sum(1 for d in g["decos"] if d["level"] > 0 or d["active"])
        act = sum(1 for d in g["decos"] if d["active"])
        pct = round(filled / total * 100) if total else 0
        out.append({"key": g["key"], "label": g["label"], "total": total,
                    "filled": filled, "active": act, "pct": pct})
        t_total += total; t_filled += filled; t_active += act
    overall = {"total": t_total, "filled": t_filled, "active": t_active,
               "pct": round(t_filled / t_total * 100) if t_total else 0}
    return out, overall, tracked, active


def _render_decorations_view(request, user, db):
    groups, tracked, active = _load_decorations(db, user.character_id)
    filled = []
    for g in groups:
        ds = [d for d in g["decos"] if d["level"] > 0 or d["active"]]
        for d in ds:
            d["maxed"] = (d["level"] == d["max_level"] and d["level"] > 0)
        if ds:
            filled.append({"key": g["key"], "label": g["label"], "decos": ds})
    return templates.TemplateResponse(request=request,
        name="profile/my_profile_decorations_view.html",
        context={"user": user, "has_character": bool(user.character_id),
                 "groups": filled, "tracked": tracked, "active": active,
                 "max_active": DECO_MAX_ACTIVE})


@router.get("/my-profile/decorations", response_class=HTMLResponse)
async def my_profile_decorations_view(request: Request, user: User = Depends(require_user),
                                      db: Session = Depends(get_db)):
    return _render_decorations_view(request, user, db)


def _active_decorations(db, cid):
    groups, _, _ = _load_decorations(db, cid)
    out = []
    for g in groups:
        for d in g["decos"]:
            if d["active"]:
                out.append(d)
    return out

# ============================ WARPET =========================================
WARPET_ATTRS = ["strength", "agility", "intelligence", "endurance", "spirit", "luck"]
WARPET_ATTR_LABELS = {
    "strength": "Strength", "agility": "Agility", "intelligence": "Intelligence",
    "endurance": "Endurance", "spirit": "Spirit", "luck": "Luck",
}
WARPET_TYPES = ["cavalry", "magic", "marksman", "infantry", "overall"]
WARPET_TYPE_LABELS = {
    "cavalry": "Cavalry", "magic": "Magic", "marksman": "Marksman",
    "infantry": "Infantry", "overall": "Overall",
}
WARPET_ATTR_MAX = 100000
WARPET_SLOTS = 8
WARPET_STAR_MAX = 3


def _load_warpet(db, cid):
    pets = db.scalars(select(WarpetRef).order_by(WarpetRef.name)).all()
    groups = []
    for t in WARPET_TYPES:
        items = [p for p in pets if p.pet_type == t]
        if items:
            groups.append({"key": t, "label": WARPET_TYPE_LABELS[t], "pets": items})
    build = None
    if cid:
        build = db.scalars(
            select(WarpetBuild).where(WarpetBuild.character_id == cid)
            .order_by(WarpetBuild.id).limit(1)).first()
    pet_slug = build.pet if build else None
    raw = (build.attributes if build else None) or {}
    attrs = {}
    for a in WARPET_ATTRS:
        try:
            attrs[a] = max(0, int(raw.get(a, 0)))
        except (TypeError, ValueError):
            attrs[a] = 0
    raw_sk = (build.skills if build else None) or []
    skills = []
    if isinstance(raw_sk, list):
        for it in raw_sk:
            if isinstance(it, dict) and it.get("slug"):
                try:
                    st = max(0, min(WARPET_STAR_MAX, int(it.get("stars", 0))))
                except (TypeError, ValueError):
                    st = 0
                skills.append({"slug": it["slug"], "stars": st})
    return build, pet_slug, attrs, skills, groups


def _talent_sort_key(name):
    if name.startswith("Advanced "):
        return (1, name)
    if name.startswith("Intense "):
        return (2, name)
    return (0, name)


def _warpet_skill_options(db, pet_slug):
    talents = []
    recommended = []
    if pet_slug:
        tal = db.scalars(select(WarpetSkillRef).where(
            WarpetSkillRef.kind == "talent",
            WarpetSkillRef.pet_slug == pet_slug)).all()
        talents = sorted(tal, key=lambda s: _talent_sort_key(s.name))
        rec_rows = db.execute(
            select(WarpetRecommendedSkill.skill_slug)
            .where(WarpetRecommendedSkill.pet_slug == pet_slug)
            .order_by(WarpetRecommendedSkill.display_order)).all()
        rec_slugs = [r[0] for r in rec_rows]
        smap = {s.slug: s for s in db.scalars(select(WarpetSkillRef).where(
            WarpetSkillRef.slug.in_(rec_slugs))).all()} if rec_slugs else {}
        recommended = [smap[sl] for sl in rec_slugs if sl in smap]
    return talents, recommended


def _warpet_generic_groups(db):
    gens = db.scalars(select(WarpetSkillRef).where(
        WarpetSkillRef.kind == "generic")).all()
    by_attr = {}
    for g in gens:
        by_attr.setdefault(g.attr_group or "", []).append(g)
    groups = []
    for a in WARPET_ATTRS:
        items = sorted(by_attr.get(a, []), key=lambda s: s.name)
        if items:
            groups.append({"attr": a, "label": WARPET_ATTR_LABELS[a], "skills": items})
    misc = sorted(by_attr.get("", []), key=lambda s: s.name)
    if misc:
        groups.append({"attr": "", "label": "Other", "skills": misc})
    return groups


def _warpet_skillmap(db):
    talents_all = db.scalars(select(WarpetSkillRef).where(
        WarpetSkillRef.kind == "talent")).all()
    tal_by_pet = {}
    for t in talents_all:
        tal_by_pet.setdefault(t.pet_slug, []).append(t)
    name_by_slug = {s.slug: s.name for s in db.scalars(select(WarpetSkillRef)).all()}
    rec_pairs = db.execute(
        select(WarpetRecommendedSkill.pet_slug, WarpetRecommendedSkill.skill_slug)
        .order_by(WarpetRecommendedSkill.pet_slug, WarpetRecommendedSkill.display_order)).all()
    rec_by_pet = {}
    for pslug, sslug in rec_pairs:
        rec_by_pet.setdefault(pslug, []).append(sslug)
    out = {}
    for p in db.scalars(select(WarpetRef)).all():
        tal = sorted(tal_by_pet.get(p.slug, []), key=lambda s: _talent_sort_key(s.name))
        out[p.slug] = {
            "talents": [{"slug": s.slug, "name": s.name} for s in tal],
            "recommended": [{"slug": sl, "name": name_by_slug.get(sl, sl)}
                            for sl in rec_by_pet.get(p.slug, [])],
        }
    return out


def _render_warpet(request, user, db, error=None, success=None):
    build, pet_slug, attrs, skills, groups = _load_warpet(db, user.character_id)
    talents, recommended = _warpet_skill_options(db, pet_slug)
    generic_groups = _warpet_generic_groups(db)
    skillmap = _warpet_skillmap(db)
    slots = []
    for i in range(WARPET_SLOTS):
        if i < len(skills):
            slots.append({"slug": skills[i]["slug"], "stars": skills[i]["stars"]})
        else:
            slots.append({"slug": "", "stars": 0})
    return templates.TemplateResponse(request=request,
        name="profile/my_profile_warpet.html",
        context={"user": user, "has_character": bool(user.character_id),
                 "groups": groups, "pet_slug": pet_slug, "attrs": attrs,
                 "attr_labels": WARPET_ATTR_LABELS, "attr_order": WARPET_ATTRS,
                 "talents": talents, "recommended": recommended,
                 "generic_groups": generic_groups,
                 "skillmap_json": json.dumps(skillmap),
                 "slots": slots,
                 "star_range": list(range(0, WARPET_STAR_MAX + 1)),
                 "error": error, "success": success})


@router.get("/my-profile/edit/warpet", response_class=HTMLResponse)
async def my_profile_warpet_edit(request: Request, user: User = Depends(require_user),
                                 db: Session = Depends(get_db)):
    return _render_warpet(request, user, db)


@router.post("/my-profile/warpet")
async def save_warpet(request: Request, user: User = Depends(require_user),
                      db: Session = Depends(get_db)):
    if not user.character_id:
        return _render_warpet(request, user, db, error="Link your character first.")
    form = await request.form()
    cid = user.character_id
    pet = (form.get("pet") or "").strip() or None
    if pet is not None:
        ok = db.scalar(select(func.count()).select_from(WarpetRef).where(WarpetRef.slug == pet))
        if not ok:
            pet = None
    def clampi(v):
        try:
            return max(0, min(WARPET_ATTR_MAX, int(v)))
        except (TypeError, ValueError):
            return 0
    attrs = {a: clampi(form.get(f"attr_{a}")) for a in WARPET_ATTRS}
    valid = {r.slug for r in db.scalars(select(WarpetSkillRef)).all()}
    skills_out = []
    seen = set()
    for i in range(WARPET_SLOTS):
        slug = (form.get(f"skill{i}") or "").strip()
        if not slug or slug in seen or slug not in valid:
            continue
        try:
            st = max(0, min(WARPET_STAR_MAX, int(form.get(f"skill{i}_stars") or 0)))
        except (TypeError, ValueError):
            st = 0
        skills_out.append({"slug": slug, "stars": st})
        seen.add(slug)
    build = db.scalars(
        select(WarpetBuild).where(WarpetBuild.character_id == cid)
        .order_by(WarpetBuild.id).limit(1)).first()
    if build is None:
        build = WarpetBuild(character_id=cid, name="Main")
        db.add(build)
    build.pet = pet
    build.attributes = attrs
    build.skills = skills_out
    db.commit()
    return _render_warpet(request, user, db, success="Warpet saved.")


def _render_warpet_view(request, user, db):
    build, pet_slug, attrs, skills, groups = _load_warpet(db, user.character_id)
    pet = None
    if pet_slug:
        pet = db.scalars(select(WarpetRef).where(WarpetRef.slug == pet_slug)).first()
    name_by_slug = {}
    if skills:
        slugs = [s["slug"] for s in skills]
        for r in db.scalars(select(WarpetSkillRef).where(WarpetSkillRef.slug.in_(slugs))).all():
            name_by_slug[r.slug] = r.name
    skills_view = [{"slug": s["slug"], "stars": s["stars"],
                    "name": name_by_slug.get(s["slug"], s["slug"])} for s in skills]
    return templates.TemplateResponse(request=request,
        name="profile/my_profile_warpet_view.html",
        context={"user": user, "has_character": bool(user.character_id),
                 "pet": pet, "attrs": attrs, "skills": skills_view,
                 "attr_labels": WARPET_ATTR_LABELS, "attr_order": WARPET_ATTRS,
                 "star_max": WARPET_STAR_MAX})


@router.get("/my-profile/warpet", response_class=HTMLResponse)
async def my_profile_warpet_view(request: Request, user: User = Depends(require_user),
                                 db: Session = Depends(get_db)):
    return _render_warpet_view(request, user, db)


def _warpet_summary(db, cid):
    build, pet_slug, attrs, skills, groups = _load_warpet(db, cid)
    if not pet_slug:
        return None
    pet = db.scalars(select(WarpetRef).where(WarpetRef.slug == pet_slug)).first()
    return {
        "pet_name": pet.name if pet else pet_slug,
        "pet_type": pet.pet_type if pet else None,
        "skills_count": len(skills),
        "stars_total": sum(sk["stars"] for sk in skills),
        "attrs_set": sum(1 for a in WARPET_ATTRS if attrs.get(a, 0) > 0),
    }

# ============================ PAIRINGS (legions) =============================
MAX_LEGIONS = 5
UNIT_TYPES = ["cavalry", "magic", "marksman", "infantry", "overall"]
UNIT_TYPE_LABELS = {"cavalry": "Cavalry", "magic": "Magic", "marksman": "Marksman",
                    "infantry": "Infantry", "overall": "Overall"}


def _pairing_pools(db, cid):
    heroes, artifacts, builds = [], [], []
    if not cid:
        return heroes, artifacts, builds
    oh = db.execute(
        select(HeroRef.id, HeroRef.slug, HeroRef.name)
        .join(MemberHero, MemberHero.hero_id == HeroRef.id)
        .where(MemberHero.character_id == cid)
        .where(((MemberHero.skill1 + MemberHero.skill2 + MemberHero.skill3 + MemberHero.skill4) > 0)
               | (MemberHero.stars > 0))
        .order_by(HeroRef.name)).all()
    heroes = [{"id": r.id, "slug": r.slug, "name": r.name} for r in oh]
    oa = db.execute(
        select(ArtifactRef.id, ArtifactRef.slug, ArtifactRef.name)
        .join(MemberArtifact, MemberArtifact.artifact_id == ArtifactRef.id)
        .where(MemberArtifact.character_id == cid)
        .where((MemberArtifact.level > 0) | (MemberArtifact.exemplar == True))
        .order_by(ArtifactRef.name)).all()
    artifacts = [{"id": r.id, "slug": r.slug, "name": r.name} for r in oa]
    for b in db.scalars(select(WarpetBuild).where(WarpetBuild.character_id == cid)
                        .order_by(WarpetBuild.id)).all():
        pet = db.scalars(select(WarpetRef).where(WarpetRef.slug == b.pet)).first() if b.pet else None
        label = (b.name or "Build")
        if pet:
            label += " \u00b7 " + pet.name
        builds.append({"id": b.id, "label": label, "pet_slug": (pet.slug if pet else None)})
    return heroes, artifacts, builds


def _load_pairings(db, cid):
    rows = {}
    if cid:
        for p in db.scalars(select(Pairing).where(Pairing.character_id == cid)).all():
            rows[p.slot] = p
    out = []
    for n in range(1, MAX_LEGIONS + 1):
        p = rows.get(n)
        out.append({"slot": n,
                    "type": p.unit_type if p else None,
                    "main": p.main_hero_id if p else None,
                    "deputy": p.deputy_hero_id if p else None,
                    "warpet": p.warpet_build_id if p else None,
                    "art1": p.artifact1_id if p else None,
                    "art2": p.artifact2_id if p else None})
    return out


def _render_pairings(request, user, db, error=None, success=None):
    heroes, artifacts, builds = _pairing_pools(db, user.character_id)
    legions = _load_pairings(db, user.character_id)
    return templates.TemplateResponse(request=request,
        name="profile/my_profile_pairings.html",
        context={"user": user, "has_character": bool(user.character_id),
                 "legions": legions, "unit_types": UNIT_TYPES, "unit_labels": UNIT_TYPE_LABELS,
                 "heroes": heroes, "artifacts": artifacts, "builds": builds,
                 "max_legions": MAX_LEGIONS, "error": error, "success": success})


@router.get("/my-profile/edit/pairings", response_class=HTMLResponse)
async def my_profile_pairings_edit(request: Request, user: User = Depends(require_user),
                                   db: Session = Depends(get_db)):
    return _render_pairings(request, user, db)


@router.post("/my-profile/pairings")
async def save_pairings(request: Request, user: User = Depends(require_user),
                        db: Session = Depends(get_db)):
    if not user.character_id:
        return _render_pairings(request, user, db, error="Link your character first.")
    form = await request.form()
    cid = user.character_id
    hero_ids = {r[0] for r in db.execute(select(HeroRef.id)).all()}
    art_ids = {r[0] for r in db.execute(select(ArtifactRef.id)).all()}
    build_ids = {b.id for b in db.scalars(
        select(WarpetBuild).where(WarpetBuild.character_id == cid)).all()}

    def pid(v, valid):
        try:
            k = int(v)
        except (TypeError, ValueError):
            return None
        return k if k in valid else None

    existing = {p.slot: p for p in db.scalars(
        select(Pairing).where(Pairing.character_id == cid)).all()}
    for n in range(1, MAX_LEGIONS + 1):
        typ = (form.get(f"l{n}_type") or "").strip() or None
        if typ not in UNIT_TYPES:
            typ = None
        mh = pid(form.get(f"l{n}_main"), hero_ids)
        dh = pid(form.get(f"l{n}_deputy"), hero_ids)
        wb = pid(form.get(f"l{n}_warpet"), build_ids)
        a1 = pid(form.get(f"l{n}_art1"), art_ids)
        a2 = pid(form.get(f"l{n}_art2"), art_ids)
        row = existing.get(n)
        if not (typ or mh or dh or wb or a1 or a2):
            if row is not None:
                db.delete(row)
            continue
        if row is None:
            row = Pairing(character_id=cid, slot=n)
            db.add(row)
        row.unit_type = typ
        row.main_hero_id = mh
        row.deputy_hero_id = dh
        row.warpet_build_id = wb
        row.artifact1_id = a1
        row.artifact2_id = a2
    db.commit()
    return _render_pairings(request, user, db, success="Pairings saved.")


def _resolve_hero(db, hid):
    if not hid:
        return None
    h = db.scalars(select(HeroRef).where(HeroRef.id == hid)).first()
    return {"name": h.name, "slug": h.slug} if h else None


def _resolve_artifact(db, aid):
    if not aid:
        return None
    a = db.scalars(select(ArtifactRef).where(ArtifactRef.id == aid)).first()
    return {"name": a.name, "slug": a.slug} if a else None


def _resolve_warpet_build(db, bid):
    if not bid:
        return None
    b = db.scalars(select(WarpetBuild).where(WarpetBuild.id == bid)).first()
    if not b:
        return None
    pet = db.scalars(select(WarpetRef).where(WarpetRef.slug == b.pet)).first() if b.pet else None
    return {"name": (b.name or "Build"),
            "pet_slug": (pet.slug if pet else None),
            "pet_name": (pet.name if pet else None)}


def _pairings_view_data(db, cid):
    if not cid:
        return []
    out = []
    for lg in _load_pairings(db, cid):
        if not (lg["type"] or lg["main"] or lg["deputy"] or lg["warpet"] or lg["art1"] or lg["art2"]):
            continue
        arts = [a for a in [_resolve_artifact(db, lg["art1"]), _resolve_artifact(db, lg["art2"])] if a]
        out.append({
            "slot": lg["slot"],
            "type": lg["type"],
            "label": UNIT_TYPE_LABELS.get(lg["type"], "Legion"),
            "main": _resolve_hero(db, lg["main"]),
            "deputy": _resolve_hero(db, lg["deputy"]),
            "warpet": _resolve_warpet_build(db, lg["warpet"]),
            "artifacts": arts,
        })
    return out


def _pairings_summary(db, cid):
    rows = _pairings_view_data(db, cid)
    if not rows:
        return None
    return {"count": len(rows), "rows": rows}


def _render_pairings_view(request, user, db):
    rows = _pairings_view_data(db, user.character_id)
    return templates.TemplateResponse(request=request,
        name="profile/my_profile_pairings_view.html",
        context={"user": user, "has_character": bool(user.character_id), "rows": rows})


@router.get("/my-profile/pairings", response_class=HTMLResponse)
async def my_profile_pairings_view(request: Request, user: User = Depends(require_user),
                                   db: Session = Depends(get_db)):
    return _render_pairings_view(request, user, db)


def _buildings_summary(db, cid):
    """Condensed Buildings summary for /my-profile (reuses building_profile_routes)."""
    if not cid:
        return None
    from . import building_profile_routes as _bld
    faction, levels = _bld._load_alloc(db, cid)
    ctx = _bld._build_context(db, cid, faction, levels)
    if not ctx.get("total_levels"):
        return None
    groups = []
    for g in ctx["groups"]:
        rows = g["rows"]
        tmax = sum(r["max_level"] for r in rows)
        tlvl = sum((min(r["level"], r["max_level"]) if r["max_level"] else r["level"]) for r in rows)
        label = g["label"]
        if label == "Treaties & Watchtowers":
            label = "Treaties"
        groups.append({
            "label": label,
            "filled": sum(1 for r in rows if r["level"] > 0),
            "total": len(rows),
            "maxed": sum(1 for r in rows if r["max_level"] and r["level"] >= r["max_level"]),
            "pct": round(100 * tlvl / tmax) if tmax else 0,
        })
    return {
        "faction_label": _bld.FACTION_LABELS.get(faction, faction),
        "maxed": ctx["maxed"],
        "count": ctx["count"],
        "pct": ctx["pct"],
        "groups": groups,
    }


def _research_summary(db, cid):
    """Condensed Research summary for /my-profile (reuses research_profile_routes)."""
    if not cid:
        return None
    from . import research_profile_routes as _rsch
    faction, economy, military = _rsch._load_alloc(db, cid)
    ctx = _rsch._build_context(db, cid, faction, economy, military)
    any_filled = any(any(r["level"] > 0 for r in t["rows"]) for t in ctx["trees"])
    if not any_filled:
        return None
    trees, total_maxed, total_count = [], 0, 0
    for t in ctx["trees"]:
        rows = t["rows"]
        trees.append({
            "label": t["label"],
            "filled": sum(1 for r in rows if r["level"] > 0),
            "total": len(rows),
            "maxed": t["maxed"],
            "pct": ctx["totals"][t["tree"]]["pct"],
        })
        total_maxed += t["maxed"]
        total_count += len(rows)
    return {
        "faction_label": _rsch.FACTION_LABELS.get(faction, faction),
        "maxed": total_maxed,
        "count": total_count,
        "trees": trees,
    }
