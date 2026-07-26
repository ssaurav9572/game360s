from __future__ import annotations
import secrets
from datetime import datetime
import math
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from utils import (
    Tournament,Notification, get_db, jloads, jdumps, utcnow,log_event)

router = APIRouter(prefix="/tournament", tags=["tournament"])

class CreateTournamentIn(BaseModel):
    name: str = Field(min_length=3, max_length=128)
    description: Optional[str] = None
    format: str = "single_elim"
    min_players: int = 4
    max_players: int = 16
    prize: Optional[str] = None
    start_at: Optional[datetime] = None

@router.post("/create", status_code=201)
def create_tournament(payload: CreateTournamentIn, request: Request,db: Session = Depends(get_db)):
    user = request.state.user
    if not user:
        raise HTTPException(401, "Authentication required")
    t = Tournament(name=payload.name, host_id=user.id,
        config_json=jdumps({
            "description": payload.description,
            "format": payload.format,
            "min_players": payload.min_players,
            "max_players": payload.max_players,
            "prize": payload.prize,
            "start_at": payload.start_at.isoformat() if payload.start_at else None,
        }),
        participants_json=jdumps([{
            "user_id": user.id, "username": user.username,
            "rating": user.rating, "seed": 1, "eliminated": False,
        }]),
        matches_json=jdumps([]),bracket_json=jdumps({}),status="registration",current_round=0)
    db.add(t); db.commit(); db.refresh(t)
    log_event("tournament_created", tournament_id=t.id, host=user.id)
    return {"ok": True, "tournament_id": t.id, "code": _gen_invite(t.id)}


@router.post("/{tid}/register")
def register_player(tid: int, request: Request, db: Session = Depends(get_db)):
    user = request.state.user
    t = db.query(Tournament).filter_by(id=tid).first()
    if not t:
        raise HTTPException(404, "Tournament not found")
    if t.status != "registration":
        raise HTTPException(400, "Registration closed")
    config = jloads(t.config_json, {})
    participants = jloads(t.participants_json, [])
    if any(p["user_id"] == user.id for p in participants):
        raise HTTPException(400, "Already registered")
    if len(participants) >= config.get("max_players", 16):
        raise HTTPException(400, "Tournament full")
    participants.append({
        "user_id": user.id, "username": user.username,
        "rating": user.rating, "seed": len(participants) + 1,
        "eliminated": False,
    })
    t.participants_json = jdumps(participants)
    db.commit()
    log_event("tournament_registered", tournament_id=tid, user=user.id)
    return {"ok": True, "seed": len(participants)}

@router.post("/{tid}/start")
def start_tournament(tid: int, request: Request, db: Session = Depends(get_db)):
    user = request.state.user
    t = db.query(Tournament).filter_by(id=tid).first()
    if not t:
        raise HTTPException(404, "Tournament not found")
    if t.host_id != user.id:
        raise HTTPException(403, "Only host can start")
    participants = jloads(t.participants_json, [])
    config = jloads(t.config_json, {})
    if len(participants) < config.get("min_players", 4):
        raise HTTPException(400, "Not enough players")
    matches = _generate_bracket(participants)
    t.matches_json = jdumps(matches)
    t.bracket_json = jdumps({"rounds": _count_rounds(len(participants))})
    t.status = "in_progress"
    t.current_round = 1
    t.started_at = utcnow()
    db.commit()
    log_event("tournament_started", tournament_id=tid, matches=len(matches))
    return {"ok": True, "matches": matches}

@router.post("/{tid}/match/{match_id}/result")
def report_match_result(tid: int, match_id: str, payload: dict,request: Request, db: Session = Depends(get_db)):
    user = request.state.user
    t = db.query(Tournament).filter_by(id=tid).first()
    if not t:
        raise HTTPException(404, "Tournament not found")
    if t.host_id != user.id:
        raise HTTPException(403, "Only host can report results")
    winner_id = int(payload.get("winner_id"))
    matches = jloads(t.matches_json, [])
    participants = jloads(t.participants_json, [])
    for m in matches:
        if m["match_id"] == match_id:
            m["winner"] = winner_id
            m["status"] = "completed"
            loser_id = m["p1"] if m["p1"] != winner_id else m["p2"]
            for p in participants:
                if p["user_id"] == loser_id:
                    p["eliminated"] = True
            break
    else:
        raise HTTPException(404, "Match not found")
    t.matches_json = jdumps(matches)
    t.participants_json = jdumps(participants)
    _advance_bracket(t, db)
    db.commit()
    notif = Notification(user_id=winner_id, type="tournament_win",title=f"You won match {match_id}!",
        body=f"Advancing in tournament '{t.name}'",data_json=jdumps({"tournament_id": t.id, "match_id": match_id}))
    db.add(notif); db.commit()
    log_event("tournament_match_reported", tournament_id=tid,match_id=match_id, winner=winner_id)
    return {"ok": True, "matches": matches, "status": t.status}

@router.get("/{tid}")
def get_tournament(tid: int, db: Session = Depends(get_db)):
    t = db.query(Tournament).filter_by(id=tid).first()
    if not t:
        raise HTTPException(404, "Tournament not found")
    return {
        "id": t.id, "name": t.name, "host_id": t.host_id,
        "status": t.status, "current_round": t.current_round,
        "config": jloads(t.config_json, {}),
        "participants": jloads(t.participants_json, []),
        "matches": jloads(t.matches_json, []),
        "bracket": jloads(t.bracket_json, {}),
        "winner_id": t.winner_id,
        "started_at": t.started_at, "ended_at": t.ended_at,
    }

@router.get("/list")
def list_tournaments(status_filter: Optional[str] = None,db: Session = Depends(get_db)):
    q = db.query(Tournament)
    if status_filter:
        q = q.filter(Tournament.status == status_filter)
    items = q.order_by(Tournament.created_at.desc()).limit(50).all()
    return [{
        "id": t.id, "name": t.name, "status": t.status,
        "participants": len(jloads(t.participants_json, [])),
        "current_round": t.current_round, "winner_id": t.winner_id,
    } for t in items]

def _gen_invite(tid: int) -> str:
    return f"TRN-{tid}-{secrets.token_hex(3).upper()}"

def _count_rounds(n: int) -> int:
    rounds = 0
    while n > 1:
        n = (n + 1) // 2
        rounds += 1
    return rounds

def _generate_bracket(participants: list) -> list:
    matches = []
    n = len(participants)
    size = 2 ** math.ceil(math.log2(n)) if n > 1 else 2
    padded = participants + [{"user_id": None, "username": "BYE"}] * (size - n)
    for i in range(0, size, 2):
        matches.append({
            "match_id": f"R1-M{i//2 + 1}",
            "round": 1,
            "p1": padded[i]["user_id"],
            "p2": padded[i + 1]["user_id"],
            "winner": None,
            "status": "pending",
            "room_id": None,
        })
    for m in matches:
        if m["p1"] is None and m["p2"] is not None:
            m["winner"] = m["p2"]
            m["status"] = "completed"
        elif m["p2"] is None and m["p1"] is not None:
            m["winner"] = m["p1"]
            m["status"] = "completed"
    return matches

def _advance_bracket(t: Tournament, db: Session):
    matches = jloads(t.matches_json, [])
    current_round = t.current_round
    round_matches = [m for m in matches if m["round"] == current_round]
    if not all(m["status"] == "completed" for m in round_matches):
        return
    winners = [m["winner"] for m in round_matches if m["winner"] is not None]
    if len(winners) == 1:
        t.winner_id = winners[0]
        t.status = "finished"
        t.ended_at = utcnow()
        log_event("tournament_finished", tournament_id=t.id, winner=winners[0])
        return
    next_round = current_round + 1
    for i in range(0, len(winners), 2):
        if i + 1 < len(winners):
            matches.append({
                "match_id": f"R{next_round}-M{i//2 + 1}",
                "round": next_round,
                "p1": winners[i], "p2": winners[i + 1],
                "winner": None, "status": "pending", "room_id": None,
            })
        else:
            matches.append({
                "match_id": f"R{next_round}-M{i//2 + 1}",
                "round": next_round,
                "p1": winners[i], "p2": None,
                "winner": winners[i], "status": "completed", "room_id": None,
            })
    t.matches_json = jdumps(matches)
    t.current_round = next_round