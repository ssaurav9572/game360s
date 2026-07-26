from __future__ import annotations
from typing import Dict
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from config import STUN_SERVERS, TURN_SERVERS, WEBRTC_ICE_TRANSPORT_POLICY
from utils import log_event, log_error

router = APIRouter(tags=["webrtc"])

_peers: Dict[int, Dict[int, WebSocket]] = {}

@router.get("/webrtc/config")
def webrtc_config():
    return {
        "iceServers": [{"urls": s} for s in STUN_SERVERS] + TURN_SERVERS,
        "iceTransportPolicy": WEBRTC_ICE_TRANSPORT_POLICY,
    }

async def webrtc_ws_endpoint(websocket: WebSocket, room_id: int, user_id: int):
    await websocket.accept()
    _peers.setdefault(room_id, {})[user_id] = websocket
    await websocket.send_json({
        "type": "webrtc_connected", "room_id": room_id, "user_id": user_id,
    })
    for peer_id, peer_ws in _peers[room_id].items():
        if peer_id == user_id:
            continue
        try:
            await peer_ws.send_json({
                "type": "peer_joined", "peer_id": user_id,
            })
            await websocket.send_json({
                "type": "peer_joined", "peer_id": peer_id,
            })
        except Exception:
            pass
    try:
        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type")
            target = data.get("target")
            if msg_type in ("offer", "answer", "ice-candidate", "media-state"):
                peer_ws = _peers.get(room_id, {}).get(target)
                if peer_ws:
                    await peer_ws.send_json({
                        "type": msg_type,
                        "from": user_id,
                        "data": data.get("data"),
                    })
                    log_event("webrtc_relay", room_id=room_id,
                              from_=user_id, to=target, kind=msg_type)
                else:
                    await websocket.send_json({
                        "type": "error", "message": "Peer not online",
                    })
            elif msg_type == "broadcast_state":
                state = data.get("state", {})
                for peer_id, peer_ws in _peers.get(room_id, {}).items():
                    if peer_id == user_id:
                        continue
                    try:
                        await peer_ws.send_json({
                            "type": "peer_state", "from": user_id, "state": state,
                        })
                    except Exception:
                        pass
            elif msg_type == "leave":
                break
    except WebSocketDisconnect:
        log_event("webrtc_ws_disconnect", room_id=room_id, user_id=user_id)
    except Exception as e:
        log_error("webrtc_ws_error", room_id=room_id, user_id=user_id, error=str(e))
    finally:
        _peers.get(room_id, {}).pop(user_id, None)
        if not _peers.get(room_id):
            _peers.pop(room_id, None)
        for peer_id, peer_ws in _peers.get(room_id, {}).items():
            try:
                await peer_ws.send_json({"type": "peer_left", "peer_id": user_id})
            except Exception:
                pass