from __future__ import annotations
import random
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session
from config import (ROLES, ROLE_DISTRIBUTION, PHASE_DURATIONS, MIN_PLAYERS)
from utils import (Room, Game, ChatMessage, User, get_db, jloads, jdumps, utcnow, ts,hub,log_event, log_error)

router = APIRouter(prefix="/game", tags=["game"])

def _shuffle_roles(n: int, distribution: Optional[dict] = None) -> List[str]:
    dist = distribution or ROLE_DISTRIBUTION.get(n) or ROLE_DISTRIBUTION[MIN_PLAYERS]
    roles = list(dist)
    random.shuffle(roles)
    return roles

def _team_of(role: str) -> str:
    return ROLES.get(role, {}).get("team", "town")

def _public_view(game: Game, requester_id: Optional[int] = None) -> Dict[str, Any]:
    roles = jloads(game.roles_json, {})
    alive = jloads(game.alive_json, [])
    my_role = roles.get(str(requester_id)) if requester_id else None
    revealed_roles: Dict[str, str] = {}
    if my_role and _team_of(my_role) == "mafia":
        for uid, role in roles.items():
            if _team_of(role) == "mafia":
                revealed_roles[uid] = role
    if my_role:
        revealed_roles[str(requester_id)] = my_role
    return {
        "game_id": game.id,
        "room_id": game.room_id,
        "status": game.status,
        "phase": game.phase,
        "round_number": game.round_number,
        "alive": alive,
        "silenced": jloads(game.silenced_json, []),
        "votes": jloads(game.votes_json, {}),
        "history": jloads(game.history_json, [])[-20:],
        "last_eliminated": jloads(game.last_eliminated_json, {}),
        "winner": game.winner,
        "my_role": my_role,
        "revealed_roles": revealed_roles,
        "phase_ends_at": jloads(game.log_json, {}).get("phase_ends_at"),
    }

def _check_winner(game: Game) -> Optional[str]:
    alive = jloads(game.alive_json, [])
    roles = jloads(game.roles_json, {})
    mafia_alive = sum(1 for uid in alive if _team_of(roles.get(str(uid), "")) == "mafia")
    town_alive = len(alive) - mafia_alive
    if mafia_alive == 0:
        return "town"
    if mafia_alive >= town_alive:
        return "mafia"
    return None

@router.post("/room/{room_id}/start")
def start_game(room_id: int, request: Request, db: Session = Depends(get_db)):
    from bot import bot_manager
    user = request.state.user
    room = db.query(Room).filter_by(id=room_id).first()
    if not room:
        raise HTTPException(404, "Room not found")
    if room.host_id != user.id:
        raise HTTPException(403, "Only host can start the game")
    players = jloads(room.players_json, [])
    if len(players) < MIN_PLAYERS:
        raise HTTPException(400, f"Need at least {MIN_PLAYERS} players")
    config = jloads(room.config_json, {})
    distribution = config.get("role_distribution")
    role_list = _shuffle_roles(len(players), distribution)
    roles = {str(p["user_id"]): role_list[i] for i, p in enumerate(players)}
    alive = [p["user_id"] for p in players]
    game = Game(room_id=room.id,status="setup",phase="lobby",round_number=0,roles_json=jdumps(roles),
        alive_json=jdumps(alive),silenced_json=jdumps([]),protected_json=jdumps([]),history_json=jdumps([]),
        votes_json=jdumps({}),actions_json=jdumps({}),last_eliminated_json=jdumps({}),log_json=jdumps({"events": []}))
    db.add(game)
    db.commit()
    db.refresh(game)
    room.status = "playing"
    room.current_game_id = game.id
    room.started_at = utcnow()
    for p in players:
        u = db.query(User).filter_by(id=p["user_id"]).first()
        if u:
            u.status = "in-game"
    db.commit()
    for p in players:
        if p.get("is_bot"):
            bot_manager.register(game.id, p["user_id"], roles[str(p["user_id"])], p["display_name"])
    log_event("game_started", game_id=game.id, room_id=room.id, players=len(players))
    return {"ok": True, "game_id": game.id}

@router.get("/{game_id}/state")
def get_state(game_id: int, request: Request, db: Session = Depends(get_db)):
    game = db.query(Game).filter_by(id=game_id).first()
    if not game:
        raise HTTPException(404, "Game not found")
    return _public_view(game, request.state.user.id if request.state.user else None)

@router.get("/{game_id}/history")
def get_history(game_id: int, db: Session = Depends(get_db)):
    game = db.query(Game).filter_by(id=game_id).first()
    if not game:
        raise HTTPException(404, "Game not found")
    return {"history": jloads(game.history_json, [])}

@router.get("/{game_id}/result")
def get_result(game_id: int, db: Session = Depends(get_db)):
    game = db.query(Game).filter_by(id=game_id).first()
    if not game:
        raise HTTPException(404, "Game not found")
    return {
        "game_id": game.id,
        "winner": game.winner,
        "roles": jloads(game.roles_json, {}),
        "alive": jloads(game.alive_json, []),
        "rounds_played": game.round_number,
        "started_at": game.started_at,
        "ended_at": game.ended_at,
    }

def _append_history(game: Game, entry: dict):
    history = jloads(game.history_json, [])
    history.append({**entry, "ts": ts()})
    game.history_json = jdumps(history)

def _set_phase(game: Game, phase: str, duration_key: str, db: Session):
    game.phase = phase
    duration = PHASE_DURATIONS.get(duration_key, 30)
    log = jloads(game.log_json, {})
    log["phase_ends_at"] = ts() + duration if duration else None
    log["phase_started_at"] = ts()
    game.log_json = jdumps(log)
    db.commit()

def _broadcast_game_state(game: Game, event: str = "state_update",extra: Optional[dict] = None):
    """Broadcast sanitized state to each connected user (handled via WS in main)."""
    # In-memory broadcast through hub is done via the WS endpoint.
    # This function is a hook used by WS loop.
    pass

async def game_ws_endpoint(websocket: WebSocket, game_id: int,user_id: int, db_session_factory):
    await websocket.accept()
    game_msg = {"type": "connected", "game_id": game_id, "user_id": user_id}
    await websocket.send_json(game_msg)
    db = db_session_factory()
    try:
        game = db.query(Game).filter_by(id=game_id).first()
        if not game:
            await websocket.send_json({"type": "error", "message": "Game not found"})
            await websocket.close()
            return
        room_id = game.room_id
        hub.connect(websocket, user_id, room_id=room_id, game_id=game_id)
        await websocket.send_json({"type": "state","data": _public_view(game, user_id)})
        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type")
            log_event("game_ws_msg", game_id=game_id, user_id=user_id, type=msg_type)
            if msg_type == "advance_phase":
                await _handle_advance(game, user_id, db, websocket, game_id, room_id)
            elif msg_type == "night_action":
                await _handle_night_action(game, user_id, data, db, room_id, game_id)
            elif msg_type == "vote":
                await _handle_vote(game, user_id, data, db, room_id, game_id)
            elif msg_type == "chat":
                await _handle_chat(game, user_id, data, db, room_id, game_id)
            elif msg_type == "ping":
                await websocket.send_json({"type": "pong", "ts": ts()})
            else:
                await websocket.send_json({"type": "error", "message": "Unknown type"})
    except WebSocketDisconnect:
        log_event("game_ws_disconnect", game_id=game_id, user_id=user_id)
    except Exception as e:
        log_error("game_ws_error", game_id=game_id, user_id=user_id, error=str(e))
    finally:
        hub.disconnect(websocket, user_id, room_id=game.room_id if game else None,
                       game_id=game_id)
        db.close()

async def _handle_advance(game: Game, user_id: int, db: Session,ws: WebSocket, game_id: int, room_id: int):
    phase = game.phase
    if phase == "lobby":
        game.status = "playing"
        game.phase = "night" 
        game.round_number = 1
        _set_phase(game, "night", "night", db)
        _append_history(game, {"round": 1, "event": "night_started"})
        await _broadcast_phase(room_id, game_id, game, "night")
    elif phase == "night":
        await _resolve_night(game, db, room_id, game_id)
    elif phase == "day_discussion":
        _set_phase(game, "voting", "voting", db)
        _append_history(game, {"round": game.round_number, "event": "voting_started"})
        await _broadcast_phase(room_id, game_id, game, "voting")
    elif phase == "voting":
        await _resolve_voting(game, db, room_id, game_id)
    elif phase == "results":
        winner = _check_winner(game)
        if winner:
            game.winner = winner
            game.status = "finished"
            game.phase = "game_over"
            game.ended_at = utcnow()
            _append_history(game, {"round": game.round_number, "event": "game_over", "winner": winner})
            db.commit()
            await hub.broadcast_game(game_id, {
                "type": "game_over", "winner": winner,
                "data": _public_view(game, None),
            })
            await _finalize_game(game, db)
        else:
            game.round_number += 1
            game.status = "night"
            _set_phase(game, "night", "night", db)
            game.votes_json = jdumps({})
            game.actions_json = jdumps({})
            game.silenced_json = jdumps([])
            game.protected_json = jdumps([])
            db.commit()
            _append_history(game, {"round": game.round_number, "event": "night_started"})
            await _broadcast_phase(room_id, game_id, game, "night")
    if ws is not None:
        await ws.send_json({"type": "phase_advanced", "phase": game.phase, "round": game.round_number})

async def _resolve_night(game: Game, db: Session, room_id: int, game_id: int):
    actions = jloads(game.actions_json, {})
    roles = jloads(game.roles_json, {})
    alive = jloads(game.alive_json, [])
    mafia_target = None
    protection_target = None
    investigation_result = None
    silenced = []
    for uid, action in actions.items():
        role = roles.get(uid)
        if not role:
            continue
        if ROLES.get(role, {}).get("action") == "kill" and action.get("target"):
            mafia_target = int(action["target"])
        elif ROLES.get(role, {}).get("action") == "protect" and action.get("target"):
            protection_target = int(action["target"])
        elif ROLES.get(role, {}).get("action") == "investigate" and action.get("target"):
            t_role = roles.get(str(action["target"]))
            investigation_result = {
                "investigator": int(uid),
                "target": int(action["target"]),
                "is_mafia": _team_of(t_role) == "mafia",
            }
        elif ROLES.get(role, {}).get("action") == "silence" and action.get("target"):
            silenced.append(int(action["target"]))
    eliminated = None
    if mafia_target and mafia_target != protection_target and mafia_target in alive:
        alive.remove(mafia_target)
        eliminated = mafia_target
    game.alive_json = jdumps(alive)
    game.silenced_json = jdumps(silenced)
    game.protected_json = jdumps([protection_target] if protection_target else [])
    game.last_eliminated_json = jdumps({
        "round": game.round_number, "user_id": eliminated, "phase": "night",
        "protected": mafia_target == protection_target,
    })
    _append_history(game, {
        "round": game.round_number, "event": "night_resolved",
        "eliminated": eliminated, "protected": mafia_target == protection_target,
    })
    _set_phase(game, "day_discussion", "day_discussion", db)
    await hub.broadcast_game(game_id, {
        "type": "phase", "phase": "day_discussion",
        "round": game.round_number,
        "eliminated": eliminated,
        "data": _public_view(game, None),
    })
    if investigation_result:
        await hub.send_to_user(investigation_result["investigator"], {
            "type": "investigation_result",
            "target": investigation_result["target"],
            "is_mafia": investigation_result["is_mafia"],
        })

async def _resolve_voting(game: Game, db: Session, room_id: int, game_id: int):
    votes = jloads(game.votes_json, {})
    alive = jloads(game.alive_json, [])
    tally: Dict[int, int] = {}
    for voter, target in votes.items():
        if int(target) in alive:
            tally[int(target)] = tally.get(int(target), 0) + 1
    if not tally:
        eliminated = None
    else:
        max_votes = max(tally.values())
        top = [uid for uid, c in tally.items() if c == max_votes]
        eliminated = random.choice(top) if len(top) > 1 else top[0]
        if eliminated in alive:
            alive.remove(eliminated)
    game.alive_json = jdumps(alive)
    game.last_eliminated_json = jdumps({
        "round": game.round_number, "user_id": eliminated, "phase": "day",
        "vote_tally": {str(k): v for k, v in tally.items()},
    })
    _append_history(game, {
        "round": game.round_number, "event": "voting_resolved",
        "eliminated": eliminated, "tally": tally,
    })
    _set_phase(game, "results", "results", db)
    await hub.broadcast_game(game_id, {
        "type": "phase", "phase": "results",
        "eliminated": eliminated, "tally": {str(k): v for k, v in tally.items()},
        "data": _public_view(game, None),
    })

async def _handle_night_action(game: Game, user_id: int, data: dict,db: Session, room_id: int, game_id: int):
    if game.phase != "night":
        await hub.send_to_user(user_id, {"type": "error", "message": "Not night phase"})
        return
    roles = jloads(game.roles_json, {})
    role = roles.get(str(user_id))
    if not role:
        await hub.send_to_user(user_id, {"type": "error", "message": "No role"})
        return
    action = ROLES.get(role, {}).get("action")
    if not action:
        await hub.send_to_user(user_id, {"type": "info", "message": "No action for your role"})
        return
    actions = jloads(game.actions_json, {})
    actions[str(user_id)] = {"action": action, "target": data.get("target")}
    game.actions_json = jdumps(actions)
    db.commit()
    await hub.send_to_user(user_id, {
        "type": "action_recorded", "action": action, "target": data.get("target"),
    })
    log_event("night_action_recorded", game_id=game_id, user_id=user_id, action=action)

async def _handle_vote(game: Game, user_id: int, data: dict,db: Session, room_id: int, game_id: int):
    if game.phase != "voting":
        await hub.send_to_user(user_id, {"type": "error", "message": "Not voting phase"})
        return
    silenced = jloads(game.silenced_json, [])
    if user_id in silenced:
        await hub.send_to_user(user_id, {"type": "error", "message": "You are silenced"})
        return
    votes = jloads(game.votes_json, {})
    votes[str(user_id)] = data.get("target")
    game.votes_json = jdumps(votes)
    db.commit()
    await hub.broadcast_game(game_id, {
        "type": "vote_cast", "voter": user_id, "votes_count": len(votes),
    })
    log_event("vote_cast", game_id=game_id, user_id=user_id, target=data.get("target"))

async def _handle_chat(game: Game, user_id: int, data: dict,db: Session, room_id: int, game_id: int):
    msg = (data.get("message") or "").strip()
    if not msg:
        return
    roles = jloads(game.roles_json, {})
    role = roles.get(str(user_id))
    is_mafia = _team_of(role) == "mafia"
    target = data.get("channel", "all")
    if target == "mafia":
        if not is_mafia or game.phase != "night":
            await hub.send_to_user(user_id, {"type": "error", "message": "Not permitted"})
            return
        msg_row = ChatMessage(room_id=room_id, game_id=game_id, user_id=user_id,username=data.get("username", "Anonymous"),
            message=msg, type="mafiachat", is_mafia_chat=True)
        db.add(msg_row); db.commit()
        roles_map = jloads(game.roles_json, {})
        for uid, r in roles_map.items():
            if _team_of(r) == "mafia":
                await hub.send_to_user(int(uid), {
                    "type": "chat", "channel": "mafia",
                    "user_id": user_id, "message": msg,
                    "username": data.get("username"),
                })
    else:
        silenced = jloads(game.silenced_json, [])
        if user_id in silenced:
            await hub.send_to_user(user_id, {"type": "error", "message": "Silenced"})
            return
        msg_row = ChatMessage(room_id=room_id, game_id=game_id, user_id=user_id,
            username=data.get("username", "Player"),message=msg, type="text")
        db.add(msg_row); db.commit()
        await hub.broadcast_game(game_id, {
            "type": "chat", "channel": "all",
            "user_id": user_id, "message": msg,
            "username": data.get("username"),
        })

async def _broadcast_phase(room_id: int, game_id: int, game: Game, phase: str):
    await hub.broadcast_game(game_id, {
        "type": "phase", "phase": phase,
        "round": game.round_number,
        "data": _public_view(game, None),
    })

async def _finalize_game(game: Game, db: Session):
    roles = jloads(game.roles_json, {})
    alive = jloads(game.alive_json, [])
    winner = game.winner
    for uid_str, role in roles.items():
        uid = int(uid_str)
        user = db.query(User).filter_by(id=uid).first()
        if not user:
            continue
        stats = jloads(user.stats_json, {})
        stats["games"] = stats.get("games", 0) + 1
        team = _team_of(role)
        stats[f"as_{team}"] = stats.get(f"as_{team}", 0) + 1
        won = (team == winner)
        if won:
            stats["wins"] = stats.get("wins", 0) + 1
            stats[f"wins_as_{team}"] = stats.get(f"wins_as_{team}", 0) + 1
            user.rating += 25
        else:
            stats["losses"] = stats.get("losses", 0) + 1
            user.rating = max(0, user.rating - 15)
        user.stats_json = jdumps(stats)
        user.status = "online"
        ach = jloads(user.achievements_json, {})
        if stats["games"] == 1 and won:
            ach["first_win"] = ts()
        if stats.get("wins_as_mafia", 0) >= 10:
            ach["mafia_master"] = ts()
        if stats.get("wins_as_town", 0) >= 10:
            ach["town_hero"] = ts()
        if stats["games"] >= 50:
            ach["veteran"] = ts()
        user.achievements_json = jdumps(ach)
        hist = jloads(user.history_json, [])
        hist.insert(0, {
            "game_id": game.id, "role": role, "won": won,
            "winner": winner, "ts": ts(),
        })
        user.history_json = jdumps(hist[:50])
    db.commit()
    log_event("game_finalized", game_id=game.id, winner=winner)