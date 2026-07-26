from __future__ import annotations
import time
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from config import MAX_PLAYERS,MIN_PLAYERS
from utils import (Room, User, get_db, redis_client,jdumps, utcnow,hub, log_event)
import secrets, string

router = APIRouter(prefix="/matchmaking", tags=["matchmaking"])

@router.post("/queue")
async def join_queue(request: Request, db: Session = Depends(get_db)):
    user = request.state.user
    if not user:
        raise HTTPException(401, "Authentication required")
    if user.status == "in-game":
        raise HTTPException(400, "Already in game")
    redis_client.zadd("mafia:mm:queue", {str(user.id): time.time()})
    user.status = "in-queue"
    db.commit()
    log_event("mm_joined", user_id=user.id)
    _try_form_room(db)
    return {"ok": True, "position": redis_client.zcard("mafia:mm:queue")}

@router.post("/leave")
def leave_queue(request: Request, db: Session = Depends(get_db)):
    user = request.state.user
    if not user:
        raise HTTPException(401, "Authentication required")
    redis_client.zrem("mafia:mm:queue", str(user.id))
    user.status = "online"
    db.commit()
    log_event("mm_left", user_id=user.id)
    return {"ok": True}

@router.get("/status")
def queue_status(request: Request, db: Session = Depends(get_db)):
    user = request.state.user
    in_queue = False
    position = None
    if user:
        score = redis_client.zscore("mafia:mm:queue", str(user.id))
        if score is not None:
            in_queue = True
            position = redis_client.zrank("mafia:mm:queue", str(user.id)) + 1
    return {
        "in_queue": in_queue,
        "position": position,
        "queue_size": redis_client.zcard("mafia:mm:queue"),
    }

def _try_form_room(db: Session):
    queued = redis_client.zrange("mafia:mm:queue", 0, MAX_PLAYERS - 1)
    if len(queued) < MIN_PLAYERS:
        return None
    players_to_pop = min(len(queued), MAX_PLAYERS)
    user_ids = [int(uid) for uid in queued[:players_to_pop]]
    first_user = db.query(User).filter_by(id=user_ids[0]).first()
    if not first_user:
        return None
    code = "".join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6))
    while db.query(Room).filter_by(code=code).first():
        code = "".join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6))
    players_json = []
    for i, uid in enumerate(user_ids):
        u = db.query(User).filter_by(id=uid).first()
        if not u:
            continue
        players_json.append({
            "user_id": u.id, "username": u.username,
            "display_name": u.display_name, "is_bot": False,
            "ready": True, "slot": i, "is_host": i == 0,
            "joined_at": utcnow().isoformat(),
        })
    room = Room(
        code=code, host_id=user_ids[0], name=f"Matchmade Room {code}",
        password_hash=None, config_json=jdumps({"voice_enabled": True, "auto": True}),
        players_json=jdumps(players_json), spectators_json=jdumps([]),
        status="waiting", mode="classic", max_players=MAX_PLAYERS, is_private=False,
    )
    db.add(room); db.commit(); db.refresh(room)
    for uid in user_ids:
        redis_client.zrem("mafia:mm:queue", str(uid))
        u = db.query(User).filter_by(id=uid).first()
        if u:
            u.status = "in-room"
    db.commit()
    for uid in user_ids:
        import asyncio
        asyncio.ensure_future(hub.send_to_user(uid, {
            "type": "match_found", "room_code": code, "room_id": room.id,
        }))
    log_event("mm_room_formed", room_id=room.id, code=code, players=len(user_ids))
    return room