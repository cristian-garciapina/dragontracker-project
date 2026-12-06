"""My Profile — "Cost to max" (lit meta.levels : coûts/power restants pour tout finir).

Module autonome, lecture seule. N'écrit rien. Pour chaque item :
  reste = somme des paliers (niveau_actuel+1 .. max) de meta.levels,
  à partir des niveaux actuels du profil du membre.
Faits de jeu (c) Farlight Games ; visuel maison.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import get_db, require_user
from .models import (
    User,
    ResearchNodeRef, ResearchAlloc,
    BuildingRef, BuildingAlloc,
)

router = APIRouter(tags=["my-profile-cost"])

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
templates = Jinja2Templates(directory=TEMPLATES_DIR)

FACTION_LABELS = {
    "league_of_order": "League of Order",
    "springwardens": "Springwardens",
    "wilderburg": "Wilderburg",
}
DEFAULT_FACTION = "league_of_order"

RES_KEYS = ("gold", "wood", "stone", "mana")
ALL_KEYS = RES_KEYS + ("time", "power")


def _zero():
    return {k: 0 for k in ALL_KEYS}


def _add(acc, other):
    for k in ALL_KEYS:
        acc[k] += other[k]


def _remaining_to_max(ref, current_level):
    """Somme des paliers strictement au-dessus du niveau actuel (jusqu'au max)."""
    acc = _zero()
    for e in (ref.meta or {}).get("levels") or []:
        try:
            lvl = int(e.get("lvl", 0))
        except (TypeError, ValueError):
            continue
        if lvl > current_level:
            for k in ALL_KEYS:
                try:
                    acc[k] += int(e.get(k, 0) or 0)
                except (TypeError, ValueError):
                    pass
    return acc


def _fnum(n):
    return f"{int(n):,}".replace(",", " ")


def _fdur(sec):
    sec = int(sec)
    d, rem = divmod(sec, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    if d:
        return f"{d} d {h} h"
    if h:
        return f"{h} h {m} min"
    return f"{m} min"


def _fmt(tot):
    out = dict(tot)
    for k in RES_KEYS:
        out[k + "_f"] = _fnum(tot[k])
    out["power_f"] = _fnum(tot["power"])
    out["time_f"] = _fdur(tot["time"])
    out["empty"] = not any(tot[k] for k in ALL_KEYS)
    return out


def _research_totals(db, cid):
    alloc = db.scalars(select(ResearchAlloc).where(ResearchAlloc.character_id == cid)).first() if cid else None
    economy = (alloc.economy or {}) if alloc else {}
    military = (alloc.military or {}) if alloc else {}
    faction = alloc.faction if alloc else DEFAULT_FACTION
    per_tree = {"economy": _zero(), "military": _zero()}
    for r in db.scalars(select(ResearchNodeRef)).all():
        if r.tree not in per_tree:
            continue
        levels = economy if r.tree == "economy" else military
        cur = int(levels.get(r.slug, 0) or 0)
        _add(per_tree[r.tree], _remaining_to_max(r, cur))
    total = _zero()
    _add(total, per_tree["economy"])
    _add(total, per_tree["military"])
    return faction, per_tree, total


def _buildings_total(db, cid):
    alloc = db.scalars(select(BuildingAlloc).where(BuildingAlloc.character_id == cid)).first() if cid else None
    levels = (alloc.levels or {}) if alloc else {}
    total = _zero()
    for r in db.scalars(select(BuildingRef)).all():
        cur = int(levels.get(r.slug, 0) or 0)
        _add(total, _remaining_to_max(r, cur))
    return total


@router.get("/my-profile/cost", response_class=HTMLResponse)
async def my_profile_cost(request: Request, user: User = Depends(require_user),
                          db: Session = Depends(get_db)):
    cid = user.character_id
    faction, r_tree, r_total = _research_totals(db, cid)
    b_total = _buildings_total(db, cid)
    grand = _zero()
    _add(grand, r_total)
    _add(grand, b_total)
    ctx = {
        "user": user,
        "has_character": bool(cid),
        "faction_label": FACTION_LABELS.get(faction, faction),
        "research": {
            "economy": _fmt(r_tree["economy"]),
            "military": _fmt(r_tree["military"]),
            "total": _fmt(r_total),
        },
        "buildings": {"total": _fmt(b_total)},
        "grand": _fmt(grand),
        "all_done": not any(grand[k] for k in ALL_KEYS),
    }
    return templates.TemplateResponse(request=request,
        name="profile/my_profile_cost.html", context=ctx)
