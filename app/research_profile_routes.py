"""My Profile — Research section (levels per node, per faction)."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import get_db, require_user
from .models import User, ResearchNodeRef, ResearchAlloc

router = APIRouter(tags=["my-profile-research"])

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
templates = Jinja2Templates(directory=TEMPLATES_DIR)

FACTIONS = [
    ("league_of_order", "League of Order"),
    ("springwardens", "Springwardens"),
    ("wilderburg", "Wilderburg"),
]
FACTION_LABELS = dict(FACTIONS)
FACTION_SLUGS = {f for f, _ in FACTIONS}
DEFAULT_FACTION = "league_of_order"

TREES = [("economy", "Economy"), ("military", "Military")]

RESEARCH_QUALITY = {
    "ore_prospecting": "t1",
    "gold_processing_1": "t1",
    "gold_mining_1": "t1",
    "forestry_1": "t1",
    "architecture_1": "t1",
    "logging_techniques_1": "t1",
    "weak_points_1": "t1",
    "container_upgrade_1": "t1",
    "military_leadership_1": "t1",
    "gem_prospecting": "t2",
    "mana_prospecting": "t2",
    "stamina_1": "t2",
    "breath_control_1": "t2",
    "ironworking_1": "t2",
    "rock_breaking_1": "t2",
    "scholarship_1": "t2",
    "advanced_mana_1": "t2",
    "mana_harvesting_1": "t2",
    "gold_processing_2": "t2",
    "ironworking_2": "t2",
    "container_upgrade_2": "t2",
    "forestry_2": "t2",
    "advanced_mana_2": "t2",
    "gold_mining_2": "t3",
    "rock_breaking_2": "t3",
    "weak_points_2": "t3",
    "military_leadership_2": "t3",
    "architecture_2": "t3",
    "supply_chains_1": "t3",
    "container_upgrade_3": "t3",
    "logging_techniques_2": "t3",
    "mana_harvesting_2": "t3",
    "stamina_2": "t3",
    "breath_control_2": "t3",
    "scholarship_2": "t4",
    "gold_processing_3": "t4",
    "gold_mining_3": "t4",
    "forestry_3": "t4",
    "logging_techniques_3": "t4",
    "ironworking_3": "t4",
    "rock_breaking_3": "t4",
    "advanced_mana_3": "t4",
    "mana_harvesting_3": "t4",
    "land_of_plenty": "t4",
    "supply_chains_2": "t4",
    "conscription_1": "t1",
    "infantry_1": "t1",
    "infantry_protection_1": "t1",
    "swift_strike_1": "t1",
    "cavalry_protection_1": "t1",
    "sharp_points_1": "t1",
    "marksman_protection_1": "t1",
    "arcane_knowledge_1": "t1",
    "magic_protection_1": "t1",
    "intelligence_gathering_1": "t1",
    "conscription_2": "t2",
    "intelligence_gathering_2": "t3",
    "pathfinding_1": "t2",
    "pathfinding_2": "t3",
    "pathfinding_3": "t5",
    "melee_assault": "t2",
    "melee_protection": "t2",
    "ranged_assault": "t2",
    "ranged_protection": "t2",
    "urban_assault": "t2",
    "urban_defense": "t2",
    "infantry_skills": "t2",
    "cavalry_skills": "t2",
    "marksman_skills": "t2",
    "magic_skills": "t2",
    "defensive_formations_1": "t3",
    "assault_strategies_1": "t3",
    "first_aid_1": "t3",
    "infantry_2": "t4",
    "infantry_protection_2": "t4",
    "swift_strike_2": "t4",
    "cavalry_protection_2": "t4",
    "sharp_points_2": "t4",
    "marksman_protection_2": "t4",
    "arcane_knowledge_2": "t4",
    "magic_protection_2": "t4",
    "defensive_formations_2": "t4",
    "assault_strategies_2": "t4",
    "first_aid_2": "t4",
    "troop_inf_2": "t2",
    "troop_inf_3": "t3",
    "troop_inf_4": "t4",
    "troop_inf_5": "t5",
    "troop_cav_2": "t2",
    "troop_cav_3": "t3",
    "troop_cav_4": "t4",
    "troop_cav_5": "t5",
    "troop_mks_2": "t2",
    "troop_mks_3": "t3",
    "troop_mks_4": "t4",
    "troop_mks_5": "t5",
    "troop_mag_2": "t2",
    "troop_mag_3": "t3",
    "troop_mag_4": "t4",
    "troop_mag_5": "t5",
    "troop_fly_4": "t4",
    "troop_fly_5": "t5",
}


def _name_for(ref, faction):
    meta = ref.meta or {}
    names = meta.get("names") or {}
    return names.get(faction) or ref.name


def _nodes_by_tree(db):
    out = {"economy": [], "military": []}
    rows = list(db.scalars(select(ResearchNodeRef)).all())

    def key(r):
        meta = r.meta or {}
        return (RESEARCH_QUALITY.get(r.slug, "t9"), meta.get("order", 0), r.id)

    rows.sort(key=key)
    for r in rows:
        if r.tree in out:
            out[r.tree].append(r)
    return out


def _load_alloc(db, cid):
    if not cid:
        return DEFAULT_FACTION, {}, {}
    row = db.scalars(select(ResearchAlloc).where(ResearchAlloc.character_id == cid)).first()
    if not row:
        return DEFAULT_FACTION, {}, {}
    faction = row.faction if row.faction in FACTION_SLUGS else DEFAULT_FACTION
    return faction, (row.economy or {}), (row.military or {})


def _build_context(db, cid, faction, economy, military):
    by_tree = _nodes_by_tree(db)
    levels_for = {"economy": economy or {}, "military": military or {}}
    trees = []
    totals = {}
    for tree, label in TREES:
        rows = []
        total = 0
        total_max = 0
        maxed = 0
        for r in by_tree[tree]:
            mx = int(r.max_level or 0)
            lvl = int(levels_for[tree].get(r.slug, 0) or 0)
            if mx:
                lvl = max(0, min(lvl, mx))
            total += lvl
            total_max += mx
            if mx and lvl >= mx:
                maxed += 1
            meta = r.meta or {}
            rows.append({
                "slug": r.slug,
                "name": _name_for(r, faction),
                "names": (meta.get("names") or {}),
                "default_name": r.name,
                "max_level": mx,
                "level": lvl,
                "quality": RESEARCH_QUALITY.get(r.slug, ""),
            })
        groups = []
        for row in rows:
            q = row["quality"] or "t9"
            if not groups or groups[-1]["tier"] != q:
                groups.append({"tier": q, "rows": []})
            groups[-1]["rows"].append(row)
        trees.append({"tree": tree, "label": label, "rows": rows, "groups": groups,
                      "count": len(rows), "maxed": maxed})
        totals[tree] = {"count": len(rows), "maxed": maxed,
                        "pct": round(100 * total / total_max) if total_max else 0}
    return {"trees": trees, "totals": totals}


def _render_edit(request, user, db, error=None, success=None):
    cid = user.character_id
    faction, economy, military = _load_alloc(db, cid)
    ctx = _build_context(db, cid, faction, economy, military)
    ctx.update({"user": user, "has_character": bool(cid), "factions": FACTIONS,
                "selected_faction": faction, "error": error, "success": success})
    return templates.TemplateResponse(request=request,
        name="profile/my_profile_research.html", context=ctx)


@router.get("/my-profile/edit/research", response_class=HTMLResponse)
async def my_profile_research_edit(request: Request, user: User = Depends(require_user),
                                   db: Session = Depends(get_db)):
    return _render_edit(request, user, db)


@router.post("/my-profile/research")
async def save_research(request: Request, user: User = Depends(require_user),
                        db: Session = Depends(get_db)):
    if not user.character_id:
        return _render_edit(request, user, db, error="Link your character first.")
    cid = user.character_id
    form = await request.form()
    faction = (form.get("faction") or "").strip()
    if faction not in FACTION_SLUGS:
        faction = DEFAULT_FACTION
    by_tree = _nodes_by_tree(db)
    maps = {"economy": {}, "military": {}}
    for tree in ("economy", "military"):
        for r in by_tree[tree]:
            raw = form.get(f"r_{r.slug}")
            try:
                v = int(raw)
            except (TypeError, ValueError):
                v = 0
            mx = int(r.max_level or 0)
            v = max(0, min(v, mx)) if mx else max(0, v)
            if v > 0:
                maps[tree][r.slug] = v
    rows = {r.faction: r for r in db.scalars(
        select(ResearchAlloc).where(ResearchAlloc.character_id == cid)).all()}
    for fac, r in list(rows.items()):
        if fac != faction:
            db.delete(r)
    row = rows.get(faction)
    if row is None:
        db.add(ResearchAlloc(character_id=cid, faction=faction,
                             economy=maps["economy"], military=maps["military"]))
    else:
        row.economy = maps["economy"]
        row.military = maps["military"]
    db.commit()
    return _render_edit(request, user, db, success="Research saved.")


def _render_view(request, user, db):
    cid = user.character_id
    faction, economy, military = _load_alloc(db, cid)
    ctx = _build_context(db, cid, faction, economy, military)
    ctx.update({"user": user, "has_character": bool(cid), "selected_faction": faction,
                "faction_label": FACTION_LABELS.get(faction, faction)})
    return templates.TemplateResponse(request=request,
        name="profile/my_profile_research_view.html", context=ctx)


@router.get("/my-profile/research", response_class=HTMLResponse)
async def my_profile_research_view(request: Request, user: User = Depends(require_user),
                                   db: Session = Depends(get_db)):
    return _render_view(request, user, db)
