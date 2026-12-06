"""
warpet_calc_routes.py — moteur Warpet (Dragon Tracker v2).

API JSON par-dessus le moteur porté (warpet_engine_pkg/, zéro dépendance codfan).
  POST /api/warpet/stats       build "moteur" (warpetName + skills {id,rank}).
  POST /api/warpet/stats-form  build "page" : pet slug + skills slug + étoiles
                               (traduits vers le moteur côté serveur) -> pour la
                               page /my-profile/edit/warpet (bouton Calculate).
Lecture seule : aucune écriture DB.
"""
from __future__ import annotations

import os
import re
import sys
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from .auth import require_user
from .models import User

_WP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "warpet_engine_pkg")
if _WP not in sys.path:
    sys.path.insert(0, _WP)

import warpet_engine as _eng   # noqa: E402
import warpet_pairing as _wp   # noqa: E402
import warpet_damage as _dmg   # noqa: E402
import warpet_optimizer as _opt   # noqa: E402

router = APIRouter(tags=["warpet-calc"])


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")


# slug -> nom warpet (pour heroHits/pairing) et slug -> id de skill (icônes = slug du nom)
PET_BY_SLUG: Dict[str, str] = {_slug(n): n for n in _wp.DEFAULT_PAIRING}
SKILL_ID_BY_SLUG: Dict[str, int] = {_slug(m.get("name", "")): i for i, m in _eng.CATALOGUE.items()}


# ---------------------------------------------------------------- API moteur
class SkillIn(BaseModel):
    id: int
    rank: int


class StatsIn(BaseModel):
    warpetName: str
    attributes: Dict[str, float]
    skills: List[Optional[SkillIn]]
    settings: Dict[str, float]
    pairing: Optional[Dict[str, Any]] = None


@router.post("/api/warpet/stats")
def warpet_stats(body: StatsIn, user: User = Depends(require_user)) -> Dict[str, Any]:
    build = {
        "warpetName": body.warpetName,
        "attributes": dict(body.attributes),
        "skills": [s.model_dump() if s else None for s in body.skills],
        "settings": dict(body.settings),
        "pairing": body.pairing,
    }
    return _dmg.compute_build_full(build)


# ---------------------------------------------------------------- API page
class SlotIn(BaseModel):
    slug: str = ""
    stars: int = 0


class FormStatsIn(BaseModel):
    pet: str = ""                                  # slug du warpet
    attributes: Dict[str, float] = {}
    skills: List[SlotIn] = []
    settings: Dict[str, float] = {"cycleDuration": 10, "targets": 3, "attackers": 2}


@router.post("/api/warpet/stats-form")
def warpet_stats_form(body: FormStatsIn, user: User = Depends(require_user)) -> Dict[str, Any]:
    warpet_name = PET_BY_SLUG.get(_slug(body.pet), body.pet)
    skills: List[Optional[Dict[str, int]]] = []
    for s in body.skills[:8]:
        if s.slug:
            sid = SKILL_ID_BY_SLUG.get(_slug(s.slug))
            if sid is not None:
                # rank = étoiles (DB directe, 0..3 — cf. warpet_calc)
                skills.append({"id": sid, "rank": max(0, min(3, int(s.stars)))})
                continue
        skills.append(None)
    build = {
        "warpetName": warpet_name,
        "attributes": {k: float(v) for k, v in body.attributes.items()},
        "skills": skills,
        "settings": dict(body.settings),
        "pairing": None,
    }
    return _dmg.compute_build_full(build)


class OptimizeIn(BaseModel):
    pet: str = ""
    attributes: Dict[str, float] = {}
    candidates: List[str] = []
    settings: Dict[str, float] = {"cycleDuration": 10, "targets": 3, "attackers": 2}


@router.post("/api/warpet/optimize-form")
def warpet_optimize_form(body: OptimizeIn, user: User = Depends(require_user)) -> Dict[str, Any]:
    warpet_name = PET_BY_SLUG.get(_slug(body.pet), body.pet)
    locked = [sid for sid, sg in _eng.SIGNATURES.items() if sg.get("pet") == warpet_name]
    cand = []
    for sl in body.candidates:
        sid = SKILL_ID_BY_SLUG.get(_slug(sl))
        if sid is not None and sid not in locked and sid not in cand:
            cand.append(sid)
    attrs = {k: float(v) for k, v in body.attributes.items()}
    res = _opt.optimize(warpet_name, attrs, dict(body.settings), cand, locked)
    res["phases"] = _opt.phases(res)
    res["warpetName"] = warpet_name
    return res
