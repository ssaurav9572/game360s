from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from sqlalchemy import desc
from config import ACHIEVEMENTS
from utils import User, Game, get_db, jloads, jdumps, log_event

router = APIRouter(prefix="/statistics", tags=["statistics"])

@router.get("/profile/{user_id}")
def profile(user_id: int, db: Session = Depends(get_db)):
    u = db.query(User).filter_by(id=user_id).first()
    if not u:
        raise HTTPException(404, "User not found")
    stats = jloads(u.stats_json, {})
    return {
        "user_id": u.id, "username": u.username,
        "display_name": u.display_name, "avatar": u.avatar,
        "rating": u.rating, "status": u.status,
        "is_guest": u.is_guest,
        "created_at": u.created_at,
        "stats": stats,
        "achievements": jloads(u.achievements_json, {}),
        "achievements_catalog": ACHIEVEMENTS,
    }

@router.get("/history/{user_id}")
def history(user_id: int, limit: int = 50, db: Session = Depends(get_db)):
    u = db.query(User).filter_by(id=user_id).first()
    if not u:
        raise HTTPException(404, "User not found")
    return {"history": jloads(u.history_json, [])[:limit]}

@router.get("/leaderboard")
def leaderboard(limit: int = 100, db: Session = Depends(get_db)):
    users = db.query(User).filter(User.is_guest == False,User.is_banned == False,).order_by(desc(User.rating)).limit(limit).all()
    return [{
        "rank": i + 1, "user_id": u.id, "username": u.username,
        "display_name": u.display_name, "rating": u.rating,
        "stats": jloads(u.stats_json, {}),
    } for i, u in enumerate(users)]

@router.get("/achievements")
def achievements_catalog():
    return {"achievements": ACHIEVEMENTS}

@router.get("/game/{game_id}/replay")
def game_replay(game_id: int, db: Session = Depends(get_db)):
    g = db.query(Game).filter_by(id=game_id).first()
    if not g:
        raise HTTPException(404, "Game not found")
    return {
        "game_id": g.id, "room_id": g.room_id,
        "roles": jloads(g.roles_json, {}),
        "history": jloads(g.history_json, []),
        "winner": g.winner,
        "rounds": g.round_number,
        "started_at": g.started_at, "ended_at": g.ended_at,
    }

@router.get("/friends/{user_id}")
def friends(user_id: int, db: Session = Depends(get_db)):
    u = db.query(User).filter_by(id=user_id).first()
    if not u:
        raise HTTPException(404, "User not found")
    friend_ids = jloads(u.friends_json, [])
    friends_list = []
    for fid in friend_ids:
        f = db.query(User).filter_by(id=fid).first()
        if f:
            friends_list.append({
                "user_id": f.id, "username": f.username,
                "display_name": f.display_name, "status": f.status,
                "rating": f.rating,
            })
    return {"friends": friends_list}

@router.post("/friends/{target_id}")
def add_friend(target_id: int, request: Request, db: Session = Depends(get_db)):
    user = request.state.user
    if not user:
        raise HTTPException(401, "Authentication required")
    if user.id == target_id:
        raise HTTPException(400, "Cannot friend yourself")
    target = db.query(User).filter_by(id=target_id).first()
    if not target:
        raise HTTPException(404, "User not found")
    friends_list = jloads(user.friends_json, [])
    if target_id in friends_list:
        raise HTTPException(400, "Already friends")
    friends_list.append(target_id)
    user.friends_json = jdumps(friends_list)
    target_friends = jloads(target.friends_json, [])
    if user.id not in target_friends:
        target_friends.append(user.id)
        target.friends_json = jdumps(target_friends)
    db.commit()
    log_event("friend_added", user=user.id, target=target_id)
    return {"ok": True}

@router.delete("/friends/{target_id}")
def remove_friend(target_id: int, request: Request, db: Session = Depends(get_db)):
    user = request.state.user
    if not user:
        raise HTTPException(401, "Authentication required")
    friends_list = jloads(user.friends_json, [])
    if target_id in friends_list:
        friends_list.remove(target_id)
        user.friends_json = jdumps(friends_list)
    db.commit()
    return {"ok": True}