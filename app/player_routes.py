"""
Player profile page.

Public (any logged-in user):
  GET  /player/{character_id}                     profile view

Staff only:
  POST /player/{character_id}/notes               add a note
  POST /player/{character_id}/notes/{id}/delete   remove a note

Notes are traceability for the staff. They are never rendered for
non-staff users.
"""
from __future__ import annotations
from fastapi import Depends as _EV_Depends
from sqlalchemy.sql import func
from sqlalchemy.orm import Session as _EV_Session
from sqlalchemy import select as _EV_select
from .models import Season as _EV_Season
from .auth import get_db as _EV_get_db
from .queries import get_prev_next_character_ids as _get_prev_next_cids  # noqa: F401
from .queries import get_player_daily_merits as _EV_gpdm

from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import get_db, require_user, require_staff
from .models import Burn, Member, Penalty, PlayerNote, Score, Season, Stat, User
from .queries import get_player_event_history

router = APIRouter(tags=["player"])
TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
templates = Jinja2Templates(directory=TEMPLATES_DIR)



def _short_merits(n):
    if not n:
        return "0"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.2f}M"
    if n >= 1_000:
        return f"{n / 1_000:.0f}K"
    return str(n)


@router.get("/player/{character_id}", response_class=HTMLResponse)
async def player_profile(
    request: Request,
    character_id: int,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    member = db.get(Member, character_id)
    if member is None:
        raise HTTPException(status_code=404, detail="Player not found")

    is_staff = user.role in ("staff", "owner")

    # Season history: keep the latest computed score per season.
    rows = db.execute(
        select(Score, Season)
        .join(Season, Score.season_id == Season.id)
        .where(Score.character_id == character_id)
        .order_by(Season.start_date.desc(), Score.computed_at.desc())
    ).all()

    burn_totals = dict(db.execute(
        select(Burn.season_id, func.coalesce(func.sum(Burn.merits_gained), 0))
        .where(Burn.character_id == character_id)
        .group_by(Burn.season_id)
    ).all())

    seen: set[int] = set()
    history: list[dict] = []
    for score, season in rows:
        if season.id in seen:
            continue
        seen.add(season.id)
        history.append({
            "season_id": season.id,
            "season_name": season.name,
            "season_start": season.start_date.isoformat(),
            "season_end": season.end_date.isoformat() if season.end_date else None,
            "season_active": season.is_active,
            "grade": score.grade or "—",
            "status": score.status,
            "mp_ratio": round(score.mp_ratio, 2),
            "start_power": score.start_power,
            "end_power": score.end_power,
            "merits_cumulative": score.merits_cumulative,
            "is_farm_account": score.is_farm_account,
            "primary_role": score.primary_role,
            "burns_total": int(burn_totals.get(season.id, 0) or 0),
            "burns_total_short": _short_merits(int(burn_totals.get(season.id, 0) or 0)),
        })

    current = history[0] if history else None
    previous = history[1] if len(history) > 1 else None
    delta = None
    if current and previous:
        delta = round(current["mp_ratio"] - previous["mp_ratio"], 2)

    latest_stat = db.scalar(
        select(Stat)
        .where(Stat.character_id == character_id)
        .order_by(Stat.snapshot_id.desc())
        .limit(1)
    )

    notes = []
    if is_staff:
        notes = list(db.scalars(
            select(PlayerNote)
            .where(PlayerNote.character_id == character_id)
            .order_by(PlayerNote.created_at.desc())
        ).all())

    active_season = db.scalar(select(Season).where(Season.is_active == True))
    all_burns = list(db.scalars(
        select(Burn)
        .where(Burn.character_id == character_id)
        .order_by(Burn.burn_date.desc(), Burn.recorded_at.desc())
    ).all())
    burns_by_season = {}
    for b in all_burns:
        burns_by_season.setdefault(b.season_id, []).append(b)
    burns_current_season = burns_by_season.get(active_season.id, []) if active_season else []

    all_penalties = list(db.scalars(
        select(Penalty)
        .where(Penalty.character_id == character_id)
        .order_by(Penalty.penalty_date.desc(), Penalty.recorded_at.desc())
    ).all())
    penalties_by_season = {}
    for _p in all_penalties:
        penalties_by_season.setdefault(_p.season_id, []).append(_p)
    penalties_current_season = penalties_by_season.get(active_season.id, []) if active_season else []

    return templates.TemplateResponse(
        request=request,
        name="player/profile.html",
        context={
            "user": user,
            "is_staff": is_staff,
            "member": member,
            "current": current,
            "previous": previous,
            "delta": delta,
            "history": history,
            "latest_stat": latest_stat,
            "notes": notes,
            "active_season": active_season,
            "burns_current_season": burns_current_season,
            "burns_by_season": burns_by_season,
            "penalties_current_season": penalties_current_season,
            "penalties_by_season": penalties_by_season,
            "event_history": get_player_event_history(db, character_id),
            "today_iso": datetime.utcnow().date().isoformat(),
            "prev_cid": _get_prev_next_cids(db, character_id)[0],
            "next_cid": _get_prev_next_cids(db, character_id)[1],
        },
    )


@router.post("/player/{character_id}/notes")
async def add_note(
    character_id: int,
    body: str = Form(...),
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
):
    member = db.get(Member, character_id)
    if member is None:
        raise HTTPException(status_code=404, detail="Player not found")

    body_clean = body.strip()
    if not body_clean:
        return RedirectResponse(url=f"/player/{character_id}#notes", status_code=303)
    if len(body_clean) > 4000:
        body_clean = body_clean[:4000]

    note = PlayerNote(
        character_id=character_id,
        body=body_clean,
        created_by=user.username,
        created_at=datetime.utcnow(),
    )
    db.add(note)
    db.commit()
    return RedirectResponse(url=f"/player/{character_id}#notes", status_code=303)


@router.post("/player/{character_id}/notes/{note_id}/delete")
async def delete_note(
    character_id: int,
    note_id: int,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
):
    note = db.get(PlayerNote, note_id)
    if note is not None and note.character_id == character_id:
        db.delete(note)
        db.commit()
    return RedirectResponse(url=f"/player/{character_id}#notes", status_code=303)



@router.post("/player/{character_id}/burns")
async def add_burn(
    character_id: int,
    merits: str = Form(""),
    merits_before: str = Form(""),
    merits_after: str = Form(""),
    burn_date: str = Form(""),
    power_before: str = Form(""),
    power_after: str = Form(""),
    target: str = Form(""),
    notes: str = Form(""),
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
):
    member = db.get(Member, character_id)
    if member is None:
        raise HTTPException(status_code=404, detail="Player not found")

    active_season = db.scalar(select(Season).where(Season.is_active == True))
    if active_season is None:
        return RedirectResponse(url=f"/player/{character_id}#burns", status_code=303)

    def _to_int(v: str) -> int | None:
        v = v.strip()
        if not v:
            return None
        try:
            return int(v.replace(" ", "").replace(",", ""))
        except ValueError:
            return None

    burn_date_val = (datetime.strptime(burn_date.strip(), "%Y-%m-%d").date() if burn_date.strip() else datetime.utcnow().date())
    md = _to_int(merits)
    mb = _to_int(merits_before)
    ma = _to_int(merits_after)
    # Direct burned-merits amount is the source of truth when provided.
    if md is not None:
        mb, ma = 0, md
    # Fallback: closest cumulative snapshot (only when no direct amount given)
    if md is None and (mb is None or ma is None):
        from .models import Snapshot, Stat
        if mb is None:
            row = db.execute(
                select(Stat.merits_total)
                .join(Snapshot, Snapshot.id == Stat.snapshot_id)
                .where(Stat.character_id == character_id)
                .where(Snapshot.season_id == active_season.id)
                .where(Snapshot.date_start != Snapshot.date_end)
                .where(Snapshot.date_end < burn_date_val)
                .order_by(Snapshot.date_end.desc())
                .limit(1)
            ).first()
            mb = int(row[0]) if row and row[0] is not None else None
        if ma is None:
            row = db.execute(
                select(Stat.merits_total)
                .join(Snapshot, Snapshot.id == Stat.snapshot_id)
                .where(Stat.character_id == character_id)
                .where(Snapshot.season_id == active_season.id)
                .where(Snapshot.date_start != Snapshot.date_end)
                .where(Snapshot.date_end >= burn_date_val)
                .order_by(Snapshot.date_end.asc())
                .limit(1)
            ).first()
            ma = int(row[0]) if row and row[0] is not None else None
    if mb is None or ma is None or ma < mb:
        return RedirectResponse(url=f"/player/{character_id}?err=burn_calc#burns", status_code=303)
    merits_gained_val = ma - mb
    burn = Burn(
        character_id=character_id,
        season_id=active_season.id,
        burn_date=burn_date_val,
        merits_gained=merits_gained_val,
        power_before=_to_int(power_before),
        power_after=_to_int(power_after),
        target=(target.strip()[:64] or None),
        notes=(notes.strip()[:2000] or None),
        recorded_by=user.username,
        recorded_at=datetime.utcnow(),
    )
    db.add(burn)
    db.commit()
    # Recompute scores if this burn carries a merits_gained value
    if burn.merits_gained:
        try:
            from .scoring import recompute_scores_for_active_season
            recompute_scores_for_active_season(db)
            db.commit()
        except Exception:
            pass
    return RedirectResponse(url=f"/player/{character_id}#burns", status_code=303)


@router.post("/player/{character_id}/burns/{burn_id}/delete")
async def delete_burn(
    character_id: int,
    burn_id: int,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
):
    burn = db.get(Burn, burn_id)
    had_merits = False
    if burn is not None and burn.character_id == character_id:
        had_merits = bool(burn.merits_gained)
        db.delete(burn)
        db.commit()
        if had_merits:
            try:
                from .scoring import recompute_scores_for_active_season
                recompute_scores_for_active_season(db)
                db.commit()
            except Exception:
                pass
    return RedirectResponse(url=f"/player/{character_id}#burns", status_code=303)


@router.post("/player/{character_id}/penalties")
async def add_penalty(
    character_id: int,
    penalty_date: str = Form(""),
    amount: str = Form(""),
    as_farming: str = Form(""),
    notes: str = Form(""),
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
):
    member = db.get(Member, character_id)
    if member is None:
        raise HTTPException(status_code=404, detail="Player not found")
    active_season = db.scalar(select(Season).where(Season.is_active == True))
    if active_season is None:
        return RedirectResponse(url=f"/player/{character_id}#penalties", status_code=303)

    def _to_int(v: str):
        v = v.strip()
        if not v:
            return None
        try:
            return int(v.replace(" ", "").replace(",", ""))
        except ValueError:
            return None

    pdate = (datetime.strptime(penalty_date.strip(), "%Y-%m-%d").date()
             if penalty_date.strip() else datetime.utcnow().date())
    amt = _to_int(amount)
    today = datetime.utcnow().date()
    # Option A: "whole day" (empty amount) only on an already-ingested day.
    if amt is None and pdate >= today:
        return RedirectResponse(url=f"/player/{character_id}?err=penalty_pending#penalties", status_code=303)
    if amt is not None and amt <= 0:
        return RedirectResponse(url=f"/player/{character_id}?err=penalty_amount#penalties", status_code=303)

    penalty = Penalty(
        character_id=character_id,
        season_id=active_season.id,
        penalty_date=pdate,
        amount=amt,
        as_farming=(as_farming.strip() != ""),
        notes=(notes.strip()[:2000] or None),
        recorded_by=user.username,
        recorded_at=datetime.utcnow(),
    )
    db.add(penalty)
    db.commit()
    try:
        from .scoring import recompute_scores_for_active_season
        recompute_scores_for_active_season(db)
        db.commit()
    except Exception:
        pass
    return RedirectResponse(url=f"/player/{character_id}#penalties", status_code=303)


@router.post("/player/{character_id}/penalties/{penalty_id}/edit")
async def edit_penalty(
    character_id: int,
    penalty_id: int,
    penalty_date: str = Form(""),
    amount: str = Form(""),
    as_farming: str = Form(""),
    notes: str = Form(""),
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
):
    penalty = db.get(Penalty, penalty_id)
    if penalty is None or penalty.character_id != character_id:
        return RedirectResponse(url=f"/player/{character_id}#penalties", status_code=303)

    def _to_int(v: str):
        v = v.strip()
        if not v:
            return None
        try:
            return int(v.replace(" ", "").replace(",", ""))
        except ValueError:
            return None

    pdate = (datetime.strptime(penalty_date.strip(), "%Y-%m-%d").date()
             if penalty_date.strip() else penalty.penalty_date)
    amt = _to_int(amount)
    today = datetime.utcnow().date()
    if amt is None and pdate >= today:
        return RedirectResponse(url=f"/player/{character_id}?err=penalty_pending#penalties", status_code=303)
    if amt is not None and amt <= 0:
        return RedirectResponse(url=f"/player/{character_id}?err=penalty_amount#penalties", status_code=303)

    penalty.penalty_date = pdate
    penalty.amount = amt
    penalty.as_farming = (as_farming.strip() != "")
    penalty.notes = (notes.strip()[:2000] or None)
    db.commit()
    try:
        from .scoring import recompute_scores_for_active_season
        recompute_scores_for_active_season(db)
        db.commit()
    except Exception:
        pass
    return RedirectResponse(url=f"/player/{character_id}#penalties", status_code=303)


@router.post("/player/{character_id}/penalties/{penalty_id}/delete")
async def delete_penalty(
    character_id: int,
    penalty_id: int,
    user: User = Depends(require_staff),
    db: Session = Depends(get_db),
):
    penalty = db.get(Penalty, penalty_id)
    if penalty is not None and penalty.character_id == character_id:
        db.delete(penalty)
        db.commit()
        try:
            from .scoring import recompute_scores_for_active_season
            recompute_scores_for_active_season(db)
            db.commit()
        except Exception:
            pass
    return RedirectResponse(url=f"/player/{character_id}#penalties", status_code=303)


@router.get("/player/{character_id}/daily-merits.json")
def daily_merits_json(character_id: int, season: int = None, db: _EV_Session = _EV_Depends(_EV_get_db)):
    all_seasons = db.execute(
        _EV_select(_EV_Season).order_by(_EV_Season.start_date.desc())
    ).scalars().all()
    if season is not None:
        target = next((s for s in all_seasons if s.id == season), None)
    else:
        target = next((s for s in all_seasons if s.is_active), None)
    if not target:
        return {"data": [], "seasons": [], "current_season_id": None}
    seasons_list = [
        {"id": s.id, "name": s.name, "is_active": bool(s.is_active)}
        for s in all_seasons
    ]
    return {
        "data": _EV_gpdm(db, character_id, target.id),
        "seasons": seasons_list,
        "current_season_id": target.id,
    }
