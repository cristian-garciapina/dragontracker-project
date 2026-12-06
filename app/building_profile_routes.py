"""My Profile — Buildings section (levels per building, per faction)."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import get_db, require_user
from .models import User, BuildingRef, BuildingAlloc

router = APIRouter(tags=["my-profile-buildings"])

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

CATEGORIES = [
    ("general", "General"),
    ("resources", "Resources"),
    ("military", "Military"),
    ("healing", "Healing"),
    ("treaties_watchtowers", "Treaties & Watchtowers"),
]
CATEGORY_LABELS = dict(CATEGORIES)
CATEGORY_ORDER = {c: i for i, (c, _) in enumerate(CATEGORIES)}


def _name_for(ref, faction):
    meta = ref.meta or {}
    names = meta.get("names") or {}
    return names.get(faction) or ref.name


def _all_refs(db):
    refs = list(db.scalars(select(BuildingRef)).all())

    def key(r):
        meta = r.meta or {}
        return (CATEGORY_ORDER.get(meta.get("category"), 99), meta.get("order", 0), r.id)

    refs.sort(key=key)
    return refs


def _load_alloc(db, cid):
    if not cid:
        return DEFAULT_FACTION, {}
    row = db.scalars(select(BuildingAlloc).where(BuildingAlloc.character_id == cid)).first()
    if not row:
        return DEFAULT_FACTION, {}
    faction = row.faction if row.faction in FACTION_SLUGS else DEFAULT_FACTION
    return faction, (row.levels or {})


def _build_context(db, cid, faction, levels):
    groups = []
    cur_cat = None
    total = 0
    total_max = 0
    for r in _all_refs(db):
        meta = r.meta or {}
        cat = meta.get("category") or "general"
        mx = int(r.max_level or 0)
        lvl = int(levels.get(r.slug, 0) or 0)
        if mx:
            lvl = max(0, min(lvl, mx))
        total += lvl
        total_max += mx
        row = {
            "slug": r.slug,
            "name": _name_for(r, faction),
            "names": (meta.get("names") or {}),
            "default_name": r.name,
            "max_level": mx,
            "level": lvl,
        }
        if cat != cur_cat:
            groups.append({"category": cat, "label": CATEGORY_LABELS.get(cat, cat.title()), "rows": []})
            cur_cat = cat
        groups[-1]["rows"].append(row)
    pct = round(100 * total / total_max) if total_max else 0
    maxed = sum(1 for g in groups for row in g["rows"]
                if row["max_level"] and row["level"] >= row["max_level"])
    count = sum(len(g["rows"]) for g in groups)
    return {"groups": groups, "total_levels": total, "total_max": total_max,
            "pct": pct, "maxed": maxed, "count": count}


def _render_edit(request, user, db, error=None, success=None):
    cid = user.character_id
    faction, levels = _load_alloc(db, cid)
    ctx = _build_context(db, cid, faction, levels)
    ctx.update({"user": user, "has_character": bool(cid), "factions": FACTIONS,
                "selected_faction": faction, "error": error, "success": success})
    return templates.TemplateResponse(request=request,
        name="profile/my_profile_buildings.html", context=ctx)


@router.get("/my-profile/edit/buildings", response_class=HTMLResponse)
async def my_profile_buildings_edit(request: Request, user: User = Depends(require_user),
                                    db: Session = Depends(get_db)):
    return _render_edit(request, user, db)


@router.post("/my-profile/buildings")
async def save_buildings(request: Request, user: User = Depends(require_user),
                         db: Session = Depends(get_db)):
    if not user.character_id:
        return _render_edit(request, user, db, error="Link your character first.")
    cid = user.character_id
    form = await request.form()
    faction = (form.get("faction") or "").strip()
    if faction not in FACTION_SLUGS:
        faction = DEFAULT_FACTION
    levels = {}
    for r in _all_refs(db):
        raw = form.get(f"b_{r.slug}")
        try:
            v = int(raw)
        except (TypeError, ValueError):
            v = 0
        mx = int(r.max_level or 0)
        v = max(0, min(v, mx)) if mx else max(0, v)
        if v > 0:
            levels[r.slug] = v
    rows = {r.faction: r for r in db.scalars(
        select(BuildingAlloc).where(BuildingAlloc.character_id == cid)).all()}
    for fac, r in list(rows.items()):
        if fac != faction:
            db.delete(r)
    row = rows.get(faction)
    if row is None:
        db.add(BuildingAlloc(character_id=cid, faction=faction, levels=levels))
    else:
        row.levels = levels
    db.commit()
    return _render_edit(request, user, db, success="Buildings saved.")


def _render_view(request, user, db):
    cid = user.character_id
    faction, levels = _load_alloc(db, cid)
    ctx = _build_context(db, cid, faction, levels)
    ctx.update({"user": user, "has_character": bool(cid), "selected_faction": faction,
                "faction_label": FACTION_LABELS.get(faction, faction)})
    return templates.TemplateResponse(request=request,
        name="profile/my_profile_buildings_view.html", context=ctx)


@router.get("/my-profile/buildings", response_class=HTMLResponse)
async def my_profile_buildings_view(request: Request, user: User = Depends(require_user),
                                    db: Session = Depends(get_db)):
    return _render_view(request, user, db)
