from __future__ import annotations
import re
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends
from sqlalchemy.orm import Session
from config import RATE_LIMIT_WS_MSG, BANNED_WORDS
from utils import (ChatMessage,get_db,hub, rate_limit,ts, log_event, log_error)

router = APIRouter(tags=["chat"])

_BANNED_RE = re.compile(r"\b(" + "|".join(re.escape(w) for w in BANNED_WORDS) + r")\b",re.IGNORECASE) if BANNED_WORDS else None

def _sanitize(text: str) -> str:
    if _BANNED_RE is None:
        return text
    return _BANNED_RE.sub(lambda m: "*" * len(m.group(0)), text)

async def chat_ws_endpoint(websocket: WebSocket, room_id: int, user_id: int,username: str, db_session_factory):
    await websocket.accept()
    await websocket.send_json({"type": "connected", "room_id": room_id})
    db = db_session_factory()
    hub.connect(websocket, user_id, room_id=room_id)
    try:
        recent = db.query(ChatMessage).filter_by(room_id=room_id).order_by(ChatMessage.id.desc()).limit(20).all()
        for m in reversed(recent):
            await websocket.send_json({
                "type": "chat", "channel": "all" if not m.is_mafia_chat else "mafia",
                "user_id": m.user_id, "username": m.username,
                "message": m.message, "ts": m.timestamp.isoformat(),
            })
        while True:
            data = await websocket.receive_json()
            if data.get("type") != "chat":
                continue
            rl_key = f"chat:{user_id}:{ts() // 60}"
            if not rate_limit(rl_key, RATE_LIMIT_WS_MSG):
                await websocket.send_json({"type": "error", "message": "Rate limit"})
                continue
            raw = (data.get("message") or "").strip()[:500]
            if not raw:
                continue
            message = _sanitize(raw)
            msg = ChatMessage(room_id=room_id, user_id=user_id, username=username,message=message, type="text", is_mafia_chat=False)
            db.add(msg); db.commit()
            await hub.broadcast_room(room_id, {
                "type": "chat", "channel": "all",
                "user_id": user_id, "username": username,
                "message": message, "ts": ts(),
            })
            log_event("chat_msg", room_id=room_id, user_id=user_id)
    except WebSocketDisconnect:
        log_event("chat_ws_disconnect", room_id=room_id, user_id=user_id)
    except Exception as e:
        log_error("chat_ws_error", room_id=room_id, user_id=user_id, error=str(e))
    finally:
        hub.disconnect(websocket, user_id, room_id=room_id)
        db.close()

@router.get("/room/{room_id}/messages")
def room_messages(room_id: int, limit: int = 50, db: Session = Depends(get_db)):
    msgs = db.query(ChatMessage).filter_by(room_id=room_id).order_by(
        ChatMessage.id.desc()
    ).limit(limit).all()
    return [{
        "id": m.id, "user_id": m.user_id, "username": m.username,
        "message": m.message, "type": m.type, "ts": m.timestamp.isoformat(),
    } for m in reversed(msgs)]