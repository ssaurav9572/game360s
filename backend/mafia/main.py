from __future__ import annotations
import asyncio
from typing import Optional
from fastapi import (FastAPI, Request, WebSocket,Depends,HTTPException)
import uvicorn
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from sqlalchemy.orm import Session
from config import (APP_NAME, APP_VERSION, CORS_ORIGINS, RATE_LIMIT_API, HOST, PORT)
from utils import (init_db, get_db, decode_token, User, rate_limit, hub,SessionLocal, log_event, log_error, ts, jloads, jdumps)
from auth import router as auth_router
from lobby import router as lobby_router
from game import router as game_router, game_ws_endpoint
from chat import router as chat_router, chat_ws_endpoint
from webrtc import router as webrtc_router, webrtc_ws_endpoint
from matchmaking import router as mm_router
from tournament import router as tournament_router
from statistics import router as stats_router
from moderation import router as moderation_router
from bot import bot_manager

app = FastAPI(title=APP_NAME, version=APP_VERSION)
app.add_middleware(CORSMiddleware,allow_origins=CORS_ORIGINS,allow_credentials=True,allow_methods=["*"],allow_headers=["*"])

class AuthMiddleware(BaseHTTPMiddleware):

    async def dispatch(self, request: Request, call_next):
        request.state.user = None
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            token = auth.split(" ", 1)[1]
            payload = decode_token(token)
            if payload and payload.get("sub"):
                db = SessionLocal()
                try:
                    user = db.query(User).filter_by(id=int(payload["sub"])).first()
                    if user and not user.is_banned:
                        request.state.user = user
                finally:
                    db.close()
        return await call_next(request)

app.add_middleware(AuthMiddleware)

@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    if request.url.path.startswith(("/auth/", "/docs", "/openapi", "/redoc")):
        return await call_next(request)
    user = getattr(request.state, "user", None)
    ip = request.client.host if request.client else "unknown"
    key = f"api:{user.id if user else ip}:{ts() // 60}"
    if not rate_limit(key, RATE_LIMIT_API):
        return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded"})
    return await call_next(request)

app.include_router(auth_router)
app.include_router(lobby_router)
app.include_router(game_router)
app.include_router(chat_router)
app.include_router(webrtc_router)
app.include_router(mm_router)
app.include_router(tournament_router)
app.include_router(stats_router)
app.include_router(moderation_router)

async def _ws_auth(websocket: WebSocket) -> Optional[int]:
    token = websocket.query_params.get("token") or websocket.headers.get("Authorization", "").replace("Bearer ", "")
    if not token:
        await websocket.close(code=4401)
        return None
    payload = decode_token(token)
    if not payload or not payload.get("sub"):
        await websocket.close(code=4401)
        return None
    return int(payload["sub"])

@app.websocket("/ws/game/{game_id}")
async def ws_game(websocket: WebSocket, game_id: int):
    user_id = await _ws_auth(websocket)
    if user_id is None:
        return
    await game_ws_endpoint(websocket, game_id, user_id, SessionLocal)

@app.websocket("/ws/chat/{room_id}")
async def ws_chat(websocket: WebSocket, room_id: int):
    user_id = await _ws_auth(websocket)
    if user_id is None:
        return
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(id=user_id).first()
        username = user.username if user else "Anonymous"
    finally:
        db.close()
    await chat_ws_endpoint(websocket, room_id, user_id, username, SessionLocal)

@app.websocket("/ws/webrtc/{room_id}")
async def ws_webrtc(websocket: WebSocket, room_id: int):
    user_id = await _ws_auth(websocket)
    if user_id is None:
        return
    await webrtc_ws_endpoint(websocket, room_id, user_id)

@app.get("/health")
def health():
    return {"status": "ok", "app": APP_NAME, "version": APP_VERSION, "ts": ts()}

@app.get("/")
def root():
    return {"app": APP_NAME, "version": APP_VERSION, "docs": "/docs"}

@app.get("/notifications")
def get_notifications(request: Request, db: Session = Depends(get_db)):
    from utils import Notification
    user = request.state.user
    if not user:
        raise HTTPException(401, "Authentication required")
    items = db.query(Notification).filter_by(user_id=user.id).order_by(
        Notification.created_at.desc()
    ).limit(50).all()
    return [{
        "id": n.id, "type": n.type, "title": n.title,
        "body": n.body, "read": n.read, "data": jloads(n.data_json, {}),
        "created_at": n.created_at,
    } for n in items]

@app.post("/notifications/{nid}/read")
def mark_read(nid: int, request: Request, db: Session = Depends(get_db)):
    from utils import Notification
    user = request.state.user
    n = db.query(Notification).filter_by(id=nid, user_id=user.id).first()
    if not n:
        raise HTTPException(404, "Notification not found")
    n.read = True
    db.commit()
    return {"ok": True}

async def _game_phase_advance_loop():
    from game import _handle_advance, _public_view,Game
    while True:
        db = SessionLocal()
        try:
            active_games = db.query(Game).filter(
                Game.status.in_(["playing", "setup", "night", "day", "voting", "results"])
            ).all()
            for game in active_games:
                if game.phase == "lobby" or game.phase == "game_over":
                    continue
                log_data = jloads(game.log_json, {})
                phase_ends_at = log_data.get("phase_ends_at")
                if phase_ends_at and ts() >= phase_ends_at:
                    alive = jloads(game.alive_json, [])
                    trigger_user_id = alive[0] if alive else game.room_id
                    await _handle_advance(game, trigger_user_id, db, None, game.id, game.room_id)
                    await hub.broadcast_game(game.id, {
                        "type": "phase_auto_advanced", "phase": game.phase
                    })    
            db.commit()
        except Exception as e:
            log_error("phase_advance_loop_error", error=str(e))
            db.rollback()
        finally:
            db.close()
        await asyncio.sleep(5)

async def _bot_auto_play_loop():
    from utils import Game,ChatMessage
    while True:
        try:
            db = SessionLocal()
            active_games = db.query(Game).filter(
                Game.status.in_(["night", "day", "voting", "results"])
            ).all()
            for game in active_games:
                brains = bot_manager.get_brains(game.id)
                if not brains:
                    continue
                alive = jloads(game.alive_json, [])
                roles = jloads(game.roles_json, {})
                state = {
                    "phase": game.phase,
                    "alive": alive,
                    "roles": roles,
                }
                actions = await bot_manager.auto_play_turn(game.id, state, hub)
                for action in actions:
                    bot_id = action["bot_id"]
                    if action["type"] == "night_action":
                        acts = jloads(game.actions_json, {})
                        acts[str(bot_id)] = {"action": "auto", "target": action["target"]}
                        game.actions_json = jdumps(acts)
                    elif action["type"] == "vote":
                        votes = jloads(game.votes_json, {})
                        votes[str(bot_id)] = action["target"]
                        game.votes_json = jdumps(votes)
                    elif action["type"] == "chat":
                        msg = ChatMessage(room_id=game.room_id, game_id=game.id,user_id=bot_id, username=action.get("username", "Bot"),
                            message=action["message"], type="text")
                        db.add(msg)
                        await hub.broadcast_game(game.id, {
                            "type": "chat", "channel": "all",
                            "user_id": bot_id, "username": action.get("username"),
                            "message": action["message"],
                        })
                db.commit()
            db.close()
        except Exception as e:
            log_error("bot_loop_error", error=str(e))
        await asyncio.sleep(2)

@app.on_event("startup")
async def on_startup():
    init_db()
    asyncio.create_task(_bot_auto_play_loop())
    asyncio.create_task(_game_phase_advance_loop())
    log_event("app_started", host=HOST, port=PORT)

@app.on_event("shutdown")
async def on_shutdown():
    log_event("app_stopped")

if __name__ == "__main__":
    uvicorn.run("main:app", host=HOST, port=PORT, reload=False)