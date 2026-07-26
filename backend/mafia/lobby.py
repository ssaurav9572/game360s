from __future__ import annotations
import secrets
import string
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from config import (ROOM_CODE_LENGTH, MAX_PLAYERS, MIN_PLAYERS, ROOM_PASSWORD_MIN_LEN,BOT_NAME_PREFIX, MAX_PLAYERS)
from utils import (Room,get_db, hash_password, verify_password, jloads, jdumps,utcnow, log_event)

router = APIRouter(prefix="/lobby", tags=["lobby"])

class CreateRoomIn(BaseModel):
    name: Optional[str] = Field(default=None, max_length=64)
    mode: str = Field(default="classic")
    max_players: int = Field(default=8, ge=MIN_PLAYERS, le=MAX_PLAYERS)
    is_private: bool = False
    password: Optional[str] = None
    voice_enabled: bool = True
    role_distribution: Optional[dict] = None 

class RoomOut(BaseModel):
    id: int
    code: str
    name: Optional[str]
    host_id: int
    mode: str
    max_players: int
    is_private: bool
    voice_enabled: bool
    status: str
    players: list
    created_at: datetime

def _gen_code() -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(ROOM_CODE_LENGTH))

@router.post("/create", response_model=RoomOut, status_code=201)
def create_room(payload: CreateRoomIn, request: Request,db: Session = Depends(get_db)):
    user = request.state.user
    if not user:
        raise HTTPException(401, "Authentication required")
    if user.is_banned:
        raise HTTPException(403, "Banned users cannot create rooms")
    pw_hash = None
    if payload.is_private and payload.password:
        if len(payload.password) < ROOM_PASSWORD_MIN_LEN:
            raise HTTPException(400, "Password too short")
        pw_hash = hash_password(payload.password)
    code = _gen_code()
    while db.query(Room).filter_by(code=code).first():
        code = _gen_code()
    players = [{
        "user_id": user.id,
        "username": user.username,
        "display_name": user.display_name,
        "is_bot": False,
        "ready": True,
        "slot": 0,
        "is_host": True,
        "joined_at": utcnow().isoformat(),
    }]
    config = {
        "voice_enabled": payload.voice_enabled,
        "role_distribution": payload.role_distribution,
        "phase_overrides": {},
    }
    room = Room(code=code,host_id=user.id,name=payload.name or f"{user.display_name}'s Room",
        password_hash=pw_hash,config_json=jdumps(config),players_json=jdumps(players),spectators_json=jdumps([]),
        status="waiting",mode=payload.mode,max_players=payload.max_players,is_private=payload.is_private)
    db.add(room)
    db.commit()
    db.refresh(room)
    user.status = "in-room"
    db.commit()
    log_event("room_created", room_id=room.id, code=code, host=user.id)
    return _serialize_room(room)

@router.get("/rooms", response_model=list[RoomOut])
def list_rooms(db: Session = Depends(get_db)):
    rooms = db.query(Room).filter(
        Room.status == "waiting",
        Room.is_private == False,
    ).order_by(Room.created_at.desc()).limit(100).all()
    return [_serialize_room(r) for r in rooms]

@router.get("/room/{code}", response_model=RoomOut)
def get_room(code: str, db: Session = Depends(get_db)):
    room = db.query(Room).filter_by(code=code).first()
    if not room:
        raise HTTPException(404, "Room not found")
    return _serialize_room(room)

@router.post("/join/{code}", response_model=RoomOut)
def join_room(code: str, payload: dict, request: Request,
              db: Session = Depends(get_db)):
    user = request.state.user
    if not user:
        raise HTTPException(401, "Authentication required")
    room = db.query(Room).filter_by(code=code).first()
    if not room:
        raise HTTPException(404, "Room not found")
    if room.status != "waiting":
        raise HTTPException(400, "Room is not joinable")
    players = jloads(room.players_json, [])
    if any(p["user_id"] == user.id for p in players):
        return _serialize_room(room)
    if len(players) >= room.max_players:
        raise HTTPException(400, "Room is full")
    if room.is_private and room.password_hash:
        pw = payload.get("password", "")
        if not verify_password(pw, room.password_hash):
            raise HTTPException(403, "Invalid room password")
    players.append({
        "user_id": user.id,
        "username": user.username,
        "display_name": user.display_name,
        "is_bot": False,
        "ready": False,
        "slot": len(players),
        "is_host": False,
        "joined_at": utcnow().isoformat(),
    })
    room.players_json = jdumps(players)
    user.status = "in-room"
    db.commit()
    log_event("room_joined", room_id=room.id, user_id=user.id)
    return _serialize_room(room)

@router.post("/leave/{code}")
def leave_room(code: str, request: Request, db: Session = Depends(get_db)):
    user = request.state.user
    if not user:
        raise HTTPException(401, "Authentication required")
    room = db.query(Room).filter_by(code=code).first()
    if not room:
        raise HTTPException(404, "Room not found")
    players = jloads(room.players_json, [])
    players = [p for p in players if p["user_id"] != user.id]
    if not players:
        room.status = "closed"
        room.closed_at = utcnow()
    else:
        if room.host_id == user.id:
            new_host = next(p for p in players if not p["is_bot"])
            room.host_id = new_host["user_id"]
            new_host["is_host"] = True
        room.players_json = jdumps(players)
    user.status = "online"
    db.commit()
    log_event("room_left", room_id=room.id, user_id=user.id)
    return {"ok": True, "players_remaining": len(players)}

def _serialize_room(room: Room) -> dict:
    return {
        "id": room.id,
        "code": room.code,
        "name": room.name,
        "host_id": room.host_id,
        "mode": room.mode,
        "max_players": room.max_players,
        "is_private": room.is_private,
        "voice_enabled": jloads(room.config_json, {}).get("voice_enabled", True),
        "status": room.status,
        "players": jloads(room.players_json, []),
        "created_at": room.created_at,
    }

class ReadyIn(BaseModel):
    ready: bool

class KickIn(BaseModel):
    user_id: int

class AddBotsIn(BaseModel):
    count: int

class UpdateConfigIn(BaseModel):
    voice_enabled: Optional[bool] = None
    role_distribution: Optional[dict] = None
    mode: Optional[str] = None
    max_players: Optional[int] = None
    phase_overrides: Optional[dict] = None

@router.post("/{room_id}/ready")
def set_ready(room_id: int, payload: ReadyIn, request: Request,db: Session = Depends(get_db)):
    user = request.state.user
    room = db.query(Room).filter_by(id=room_id).first()
    if not room:
        raise HTTPException(404, "Room not found")
    players = jloads(room.players_json, [])
    for p in players:
        if p["user_id"] == user.id:
            p["ready"] = payload.ready
            room.players_json = jdumps(players)
            db.commit()
            log_event("player_ready", room_id=room_id, user_id=user.id, ready=payload.ready)
            return {"ok": True, "ready": payload.ready, "player": p}
    raise HTTPException(403, "Not in room")

@router.post("/{room_id}/kick")
def kick_player(room_id: int, payload: KickIn, request: Request,db: Session = Depends(get_db)):
    user = request.state.user
    room = db.query(Room).filter_by(id=room_id).first()
    if not room:
        raise HTTPException(404, "Room not found")
    if room.host_id != user.id:
        raise HTTPException(403, "Only host can kick")
    players = jloads(room.players_json, [])
    players = [p for p in players if p["user_id"] != payload.user_id]
    room.players_json = jdumps(players)
    db.commit()
    log_event("player_kicked", room_id=room_id, target=payload.user_id, by=user.id)
    return {"ok": True, "players": players}

@router.post("/{room_id}/bots")
def add_bots(room_id: int, payload: AddBotsIn, request: Request,db: Session = Depends(get_db)):
    user = request.state.user
    room = db.query(Room).filter_by(id=room_id).first()
    if not room:
        raise HTTPException(404, "Room not found")
    if room.host_id != user.id:
        raise HTTPException(403, "Only host can add bots")
    players = jloads(room.players_json, [])
    available = room.max_players - len(players)
    count = min(payload.count, available)
    if count <= 0:
        raise HTTPException(400, "Room is full")
    for i in range(count):
        bot_id = -(secrets.randbelow(10**9) + 1)
        players.append({
            "user_id": bot_id,
            "username": f"{BOT_NAME_PREFIX}-{secrets.token_hex(2)}",
            "display_name": f"{BOT_NAME_PREFIX} {secrets.token_hex(2).upper()}",
            "is_bot": True,
            "ready": True,
            "slot": len(players),
            "is_host": False,
            "joined_at": utcnow().isoformat(),
        })
    room.players_json = jdumps(players)
    db.commit()
    log_event("bots_added", room_id=room_id, count=count, by=user.id)
    return {"ok": True, "players": players}

@router.put("/{room_id}/config")
def update_config(room_id: int, payload: UpdateConfigIn, request: Request,db: Session = Depends(get_db)):
    user = request.state.user
    room = db.query(Room).filter_by(id=room_id).first()
    if not room:
        raise HTTPException(404, "Room not found")
    if room.host_id != user.id:
        raise HTTPException(403, "Only host can update config")
    config = jloads(room.config_json, {})
    if payload.voice_enabled is not None:
        config["voice_enabled"] = payload.voice_enabled
    if payload.role_distribution is not None:
        config["role_distribution"] = payload.role_distribution
    if payload.phase_overrides is not None:
        config["phase_overrides"] = payload.phase_overrides
    if payload.mode is not None:
        room.mode = payload.mode
    if payload.max_players is not None:
        room.max_players = payload.max_players
    room.config_json = jdumps(config)
    db.commit()
    log_event("room_config_updated", room_id=room_id, by=user.id)
    return {"ok": True, "config": config, "mode": room.mode, "max_players": room.max_players}

@router.get("/{room_id}/state")
def room_state(room_id: int, request: Request, db: Session = Depends(get_db)):
    room = db.query(Room).filter_by(id=room_id).first()
    if not room:
        raise HTTPException(404, "Room not found")
    return {
        "room_id": room.id,
        "code": room.code,
        "host_id": room.host_id,
        "status": room.status,
        "mode": room.mode,
        "players": jloads(room.players_json, []),
        "config": jloads(room.config_json, {}),
        "current_game_id": room.current_game_id,
    }

@router.post("/{room_id}/close")
def close_room(room_id: int, request: Request, db: Session = Depends(get_db)):
    user = request.state.user
    room = db.query(Room).filter_by(id=room_id).first()
    if not room:
        raise HTTPException(404, "Room not found")
    if room.host_id != user.id:
        raise HTTPException(403, "Only host can close")
    room.status = "closed"
    room.closed_at = utcnow()
    db.commit()
    log_event("room_closed", room_id=room_id, by=user.id)
    return {"ok": True}