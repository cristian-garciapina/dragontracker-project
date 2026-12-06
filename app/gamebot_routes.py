"""
Gamebot inbox — reception, owner validation tab, captures, export.

See GAMEBOT-PROJET.md. The gamebot runs on Cristian's PC, observes Call
of Dragons, and drops a case here. Nothing enters the M/P without the
owner accepting the case in /staff/gamebot.

Routes:
  POST /api/gamebot/cases                      bot drop (GAMEBOT_TOKEN, idempotent)
  GET  /staff/gamebot                          owner validation tab
  POST /staff/gamebot/{id}/accept              create burn + recompute, log decision
  POST /staff/gamebot/{id}/reject              log rejection with reason
  GET  /staff/gamebot/capture/{id}/{which}     serve a case screenshot (owner only)
  GET  /staff/gamebot/export                   zip: cases + decisions + captures
"""
from __future__ import annotations

import csv
import io
import json
import zipfile
from datetime import datetime, date
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    RedirectResponse,
    StreamingResponse,
)
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import get_db, require_owner
from .security import require_gamebot_token
from .uploads import SCREENSHOTS_ROOT, UploadError, save_screenshot
from .models import Burn, GamebotCase, GamebotDecision, Member, Season, User

router = APIRouter(tags=["gamebot"])
TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
templates = Jinja2Templates(directory=TEMPLATES_DIR)

GAMEBOT_SUBDIR = "gamebot"
REJECT_REASONS = [
    ("wrong_player", "Wrong player"),
    ("cancelled_missed", "Cancelled rally missed"),
    ("unreadable", "Unreadable capture"),
    ("duplicate", "Duplicate"),
    ("other", "Other"),
]


# --- helpers --------------------------------------------------------------

def _to_int(v) -> Optional[int]:
    if v is None:
        return None
    if isinstance(v, int):
        return v
    s = str(v).strip()
    if not s:
        return None
    try:
        return int(s.replace(" ", "").replace(",", ""))
    except ValueError:
        return None


def _clip(v, n: int) -> Optional[str]:
    if v is None:
        return None
    s = str(v).strip()
    return s[:n] if s else None


def _parse_dt(v) -> Optional[datetime]:
    """Parse an ISO-8601 UTC timestamp (accepts a trailing Z)."""
    if not v:
        return None
    s = str(v).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    # Store naive UTC, consistent with the rest of the app (datetime.utcnow()).
    if dt.tzinfo is not None:
        dt = dt.astimezone().replace(tzinfo=None)
    return dt


def _bot_values(case: GamebotCase) -> dict:
    """The values the bot proposed, for the decision log."""
    mg = None
    if case.merits_before is not None and case.merits_after is not None:
        mg = case.merits_after - case.merits_before
    return {
        "character_id": case.character_id,
        "merits_gained": mg,
        "power_before": case.power_before,
        "power_after": case.power_after,
        "burn_date": case.ended_at.date().isoformat() if case.ended_at else None,
        "target": case.attacker_name_raw,
        "outcome": case.outcome,
    }


def _suggested_merits(case: GamebotCase) -> Optional[int]:
    if case.merits_before is not None and case.merits_after is not None:
        d = case.merits_after - case.merits_before
        return d if d >= 0 else None
    return None


def _case_view(db: Session, case: GamebotCase) -> dict:
    member = db.get(Member, case.character_id) if case.character_id else None
    bdate = case.ended_at.date().isoformat() if case.ended_at else datetime.utcnow().date().isoformat()
    return {
        "c": case,
        "member": member,
        "member_name": member.current_name if member else None,
        "suggested_merits": _suggested_merits(case),
        "default_burn_date": bdate,
        "has_before": bool(case.screenshot_before),
        "has_after": bool(case.screenshot_after),
    }


# --- reception (bot → Aegis) ---------------------------------------------

@router.post("/api/gamebot/cases")
async def gamebot_receive(
    payload: str = Form(...),
    before: Optional[UploadFile] = File(None),
    after: Optional[UploadFile] = File(None),
    _: None = Depends(require_gamebot_token),
    db: Session = Depends(get_db),
):
    # Tolere un BOM / des espaces en tete (utf-8-sig retire un BOM eventuel).
    raw = payload.encode("utf-8", "ignore").decode("utf-8-sig", "ignore").strip()
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="Invalid JSON payload.")
    if not isinstance(data, dict):
        raise HTTPException(status_code=400, detail="Payload must be a JSON object.")

    case_key = (data.get("case_key") or "")
    case_key = str(case_key).strip()
    if not case_key:
        raise HTTPException(status_code=400, detail="Missing case_key.")

    # Idempotent: a case received twice is stored once.
    existing = db.scalar(select(GamebotCase).where(GamebotCase.case_key == case_key))
    if existing is not None:
        return {"status": "ok", "duplicate": True, "id": existing.id}

    conf = data.get("confidence")
    case = GamebotCase(
        task=_clip(data.get("task"), 32) or "rally_burn",
        case_key=case_key[:128],
        status="pending",
        character_id=_to_int(data.get("character_id")),
        target_name_raw=_clip(data.get("target_name_raw"), 128),
        attacker_name_raw=_clip(data.get("attacker_name_raw"), 128),
        attacker_coords=_clip(data.get("attacker_coords"), 32),
        target_coords=_clip(data.get("target_coords"), 32),
        detected_at=_parse_dt(data.get("detected_at")),
        ended_at=_parse_dt(data.get("ended_at")),
        before_at=_parse_dt(data.get("before_at")),
        after_at=_parse_dt(data.get("after_at")),
        outcome=_clip(data.get("outcome"), 16),
        power_before=_to_int(data.get("power_before")),
        power_after=_to_int(data.get("power_after")),
        merits_before=_to_int(data.get("merits_before")),
        merits_after=_to_int(data.get("merits_after")),
        confidence=conf if isinstance(conf, dict) else None,
        bot_version=_clip(data.get("bot_version"), 32),
        bot_config_hash=_clip(data.get("bot_config_hash"), 64),
        payload=data,
        received_at=datetime.utcnow(),
    )
    db.add(case)
    db.flush()  # assign case.id for the screenshot filenames

    try:
        if before is not None and before.filename:
            case.screenshot_before = await save_screenshot(
                before, GAMEBOT_SUBDIR, f"{case.id}_before"
            )
        if after is not None and after.filename:
            case.screenshot_after = await save_screenshot(
                after, GAMEBOT_SUBDIR, f"{case.id}_after"
            )
    except UploadError as e:
        raise HTTPException(status_code=400, detail=str(e))

    db.commit()
    return {"status": "ok", "id": case.id}


# --- owner validation tab -------------------------------------------------

@router.get("/staff/gamebot", response_class=HTMLResponse)
async def gamebot_inbox(
    request: Request,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    pending_rows = list(db.scalars(
        select(GamebotCase)
        .where(GamebotCase.status == "pending")
        .order_by(GamebotCase.received_at.desc())
    ).all())
    history_rows = list(db.scalars(
        select(GamebotCase)
        .where(GamebotCase.status != "pending")
        .order_by(GamebotCase.received_at.desc())
        .limit(100)
    ).all())

    pending = [_case_view(db, c) for c in pending_rows]
    history = [_case_view(db, c) for c in history_rows]

    active_season = db.scalar(select(Season).where(Season.is_active == True))

    return templates.TemplateResponse(
        request=request,
        name="staff/gamebot.html",
        context={
            "user": user,
            "pending": pending,
            "history": history,
            "active_season": active_season,
            "reject_reasons": REJECT_REASONS,
            "today_iso": datetime.utcnow().date().isoformat(),
            "err": request.query_params.get("err"),
        },
    )


@router.post("/staff/gamebot/{case_id}/accept")
async def gamebot_accept(
    case_id: int,
    character_id: str = Form(""),
    merits_gained: str = Form(""),
    power_before: str = Form(""),
    power_after: str = Form(""),
    burn_date: str = Form(""),
    target: str = Form(""),
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    case = db.get(GamebotCase, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")
    if case.status != "pending":
        return RedirectResponse(url="/staff/gamebot", status_code=303)

    cid = _to_int(character_id) if character_id.strip() else case.character_id
    md = _to_int(merits_gained)
    member = db.get(Member, cid) if cid else None
    active_season = db.scalar(select(Season).where(Season.is_active == True))

    if member is None:
        return RedirectResponse(url="/staff/gamebot?err=member", status_code=303)
    if active_season is None:
        return RedirectResponse(url="/staff/gamebot?err=season", status_code=303)
    if md is None or md <= 0:
        return RedirectResponse(url="/staff/gamebot?err=merits", status_code=303)

    if burn_date.strip():
        try:
            bdate = datetime.strptime(burn_date.strip(), "%Y-%m-%d").date()
        except ValueError:
            return RedirectResponse(url="/staff/gamebot?err=date", status_code=303)
    elif case.ended_at:
        bdate = case.ended_at.date()
    else:
        bdate = datetime.utcnow().date()

    target_final = (target.strip()[:64] or (case.attacker_name_raw or None))

    # Mirror add_burn, but merits_gained is the direct validated amount.
    burn = Burn(
        character_id=cid,
        season_id=active_season.id,
        burn_date=bdate,
        merits_gained=md,
        power_before=_to_int(power_before),
        power_after=_to_int(power_after),
        target=target_final,
        notes=f"gamebot case #{case.id}"[:2000],
        recorded_by=f"gamebot:{user.username}"[:64],
        recorded_at=datetime.utcnow(),
    )
    db.add(burn)
    db.commit()

    # Unlike add_burn (which swallows a recompute failure), we record it.
    recompute_ok = True
    try:
        from .scoring import recompute_scores_for_active_season
        recompute_scores_for_active_season(db)
        db.commit()
    except Exception:
        recompute_ok = False
        db.rollback()

    bot_vals = _bot_values(case)
    final_vals = {
        "character_id": cid,
        "merits_gained": md,
        "power_before": _to_int(power_before),
        "power_after": _to_int(power_after),
        "burn_date": bdate.isoformat(),
        "target": target_final,
    }
    changed = any(
        bot_vals.get(k) != final_vals.get(k)
        for k in ("character_id", "merits_gained", "power_before", "power_after", "burn_date")
    )

    case.status = "accepted"
    case.burn_id = burn.id
    case.recompute_ok = recompute_ok

    decision = GamebotDecision(
        case_id=case.id,
        decision="modified" if changed else "accepted",
        values_bot=bot_vals,
        values_final=final_vals,
        decided_by=user.username,
        decided_at=datetime.utcnow(),
    )
    db.add(decision)
    db.commit()

    return RedirectResponse(url="/staff/gamebot", status_code=303)


@router.post("/staff/gamebot/{case_id}/reject")
async def gamebot_reject(
    case_id: int,
    reject_reason: str = Form(""),
    comment: str = Form(""),
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    case = db.get(GamebotCase, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")
    if case.status != "pending":
        return RedirectResponse(url="/staff/gamebot", status_code=303)

    case.status = "rejected"
    decision = GamebotDecision(
        case_id=case.id,
        decision="rejected",
        reject_reason=(reject_reason.strip()[:32] or None),
        values_bot=_bot_values(case),
        comment=(comment.strip()[:2000] or None),
        decided_by=user.username,
        decided_at=datetime.utcnow(),
    )
    db.add(decision)
    db.commit()
    return RedirectResponse(url="/staff/gamebot", status_code=303)


# --- capture serving (owner only, NOT under /static) ----------------------

@router.get("/staff/gamebot/capture/{case_id}/{which}")
async def gamebot_capture(
    case_id: int,
    which: str,
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    if which not in ("before", "after"):
        raise HTTPException(status_code=404, detail="Not found")
    case = db.get(GamebotCase, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Not found")
    stored = case.screenshot_before if which == "before" else case.screenshot_after
    if not stored:
        raise HTTPException(status_code=404, detail="No capture")

    p = Path(stored).resolve()
    root = (Path(SCREENSHOTS_ROOT) / GAMEBOT_SUBDIR).resolve()
    try:
        p.relative_to(root)
    except ValueError:
        raise HTTPException(status_code=404, detail="Not found")
    if not p.is_file():
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(str(p))


# --- export ---------------------------------------------------------------

@router.get("/staff/gamebot/export")
async def gamebot_export(
    scope: str = "all",
    since: str = "",
    to: str = "",
    user: User = Depends(require_owner),
    db: Session = Depends(get_db),
):
    q = select(GamebotCase)
    since_dt = None
    to_dt = None
    if since.strip():
        since_dt = _parse_dt(since if "T" in since else since + "T00:00:00")
    if to.strip():
        to_dt = _parse_dt(to if "T" in to else to + "T23:59:59")
    if since_dt is not None:
        q = q.where(GamebotCase.received_at >= since_dt)
    if to_dt is not None:
        q = q.where(GamebotCase.received_at <= to_dt)
    cases = list(db.scalars(q.order_by(GamebotCase.id)).all())

    case_ids = [c.id for c in cases]
    decisions = []
    if case_ids:
        decisions = list(db.scalars(
            select(GamebotDecision)
            .where(GamebotDecision.case_id.in_(case_ids))
            .order_by(GamebotDecision.case_id)
        ).all())

    if scope == "modified_rejected":
        keep = {d.case_id for d in decisions if d.decision in ("modified", "rejected")}
        cases = [c for c in cases if c.id in keep]
        case_ids = [c.id for c in cases]
        decisions = [d for d in decisions if d.case_id in keep]

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        # cases.csv
        s = io.StringIO()
        w = csv.writer(s)
        cols = [
            "id", "task", "case_key", "status", "character_id",
            "target_name_raw", "attacker_name_raw", "attacker_coords",
            "target_coords", "detected_at", "ended_at", "before_at", "after_at",
            "outcome", "power_before", "power_after", "merits_before",
            "merits_after", "bot_version", "bot_config_hash", "burn_id",
            "recompute_ok", "received_at",
        ]
        w.writerow(cols)
        for c in cases:
            w.writerow([getattr(c, k) for k in cols])
        zf.writestr("cases.csv", s.getvalue())

        # decisions.csv
        s = io.StringIO()
        w = csv.writer(s)
        dcols = [
            "id", "case_id", "decision", "reject_reason",
            "values_bot", "values_final", "comment", "decided_by", "decided_at",
        ]
        w.writerow(dcols)
        for d in decisions:
            row = []
            for k in dcols:
                v = getattr(d, k)
                if isinstance(v, dict):
                    v = json.dumps(v, ensure_ascii=False)
                row.append(v)
            w.writerow(row)
        zf.writestr("decisions.csv", s.getvalue())

        # captures/
        bot_info = {}
        for c in cases:
            bot_info[c.id] = {
                "bot_version": c.bot_version,
                "bot_config_hash": c.bot_config_hash,
            }
            for which, stored in (("before", c.screenshot_before),
                                  ("after", c.screenshot_after)):
                if not stored:
                    continue
                p = Path(stored)
                if p.is_file():
                    ext = p.suffix or ".img"
                    try:
                        zf.writestr(f"captures/{c.id}_{which}{ext}", p.read_bytes())
                    except OSError:
                        pass

        zf.writestr("bot_info.json", json.dumps(bot_info, ensure_ascii=False, indent=2))

    buf.seek(0)
    stamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    headers = {"Content-Disposition": f'attachment; filename="gamebot_export_{stamp}.zip"'}
    return StreamingResponse(buf, media_type="application/zip", headers=headers)
