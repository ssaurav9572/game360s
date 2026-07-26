from __future__ import annotations
import json
import time
import logging
import logging.handlers
from datetime import datetime
from typing import Any, Dict,Optional, Set
import bcrypt
import jwt
import redis
from fastapi import WebSocket
from sqlalchemy import (create_engine, Column, Integer, String, Text, DateTime, Boolean)
from sqlalchemy.orm import sessionmaker, declarative_base
from config import (DATABASE_URL, REDIS_URL, DB_POOL_SIZE, DB_MAX_OVERFLOW, DB_POOL_RECYCLE,JWT_SECRET, JWT_ALGORITHM, LOG_LEVEL, LOG_FORMAT, 
                LOG_DIR, LOG_FILE,LOG_MAX_BYTES, LOG_BACKUP_COUNT)

LOG_DIR.mkdir(parents=True, exist_ok=True)
logger = logging.getLogger("mafia")
logger.setLevel(getattr(logging, LOG_LEVEL, logging.INFO))
logger.propagate = False
_fmt = logging.Formatter(LOG_FORMAT)
_file = logging.handlers.RotatingFileHandler(LOG_FILE, maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUP_COUNT, encoding="utf-8")
_file.setFormatter(_fmt)
_console = logging.StreamHandler()
_console.setFormatter(_fmt)
if not logger.handlers:
    logger.addHandler(_file)
    logger.addHandler(_console)

def log_event(event: str, **kw):
    logger.info(f"{event} | {json.dumps(kw, default=str, ensure_ascii=False)}")

def log_error(event: str, **kw):
    logger.error(f"{event} | {json.dumps(kw, default=str, ensure_ascii=False)}")

engine = create_engine(DATABASE_URL,pool_size=DB_POOL_SIZE,max_overflow=DB_MAX_OVERFLOW,pool_pre_ping=True,pool_recycle=DB_POOL_RECYCLE,echo=False)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

redis_client = redis.from_url(REDIS_URL, decode_responses=True)

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(64), unique=True, nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=True, index=True)
    password_hash = Column(String(255), nullable=True)
    is_guest = Column(Boolean, default=False, nullable=False)
    display_name = Column(String(64), nullable=False)
    avatar = Column(String(512), nullable=True)
    rating = Column(Integer, default=1000, nullable=False)
    status = Column(String(32), default="offline", nullable=False)  # offline/online/in-room/in-game
    settings_json = Column(Text, nullable=True)  
    friends_json = Column(Text, nullable=True) 
    blocklist_json = Column(Text, nullable=True)
    achievements_json = Column(Text, nullable=True)
    stats_json = Column(Text, nullable=True) 
    history_json = Column(Text, nullable=True)
    last_login = Column(DateTime, nullable=True)
    last_ip = Column(String(64), nullable=True)
    is_admin = Column(Boolean, default=False, nullable=False)
    is_banned = Column(Boolean, default=False, nullable=False)
    ban_reason = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

class Room(Base):
    __tablename__ = "rooms"
    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(32), unique=True, nullable=False, index=True)
    host_id = Column(Integer, nullable=False, index=True)
    name = Column(String(128), nullable=True)
    password_hash = Column(String(255), nullable=True)
    config_json = Column(Text, nullable=True)    
    players_json = Column(Text, nullable=True)  
    spectators_json = Column(Text, nullable=True)
    status = Column(String(32), default="waiting", nullable=False)
    current_game_id = Column(Integer, nullable=True)
    mode = Column(String(32), default="classic", nullable=False)
    max_players = Column(Integer, default=8, nullable=False)
    is_private = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    started_at = Column(DateTime, nullable=True)
    closed_at = Column(DateTime, nullable=True)

class Game(Base):
    __tablename__ = "games"
    id = Column(Integer, primary_key=True, autoincrement=True)
    room_id = Column(Integer, nullable=False, index=True)
    status = Column(String(32), default="setup", nullable=False) 
    phase = Column(String(32), default="lobby", nullable=False)
    round_number = Column(Integer, default=0, nullable=False)
    roles_json = Column(Text, nullable=True)    
    alive_json = Column(Text, nullable=True) 
    silenced_json = Column(Text, nullable=True)  
    protected_json = Column(Text, nullable=True)
    history_json = Column(Text, nullable=True)  
    votes_json = Column(Text, nullable=True)  
    actions_json = Column(Text, nullable=True)  
    last_eliminated_json = Column(Text, nullable=True)
    winner = Column(String(32), nullable=True)
    log_json = Column(Text, nullable=True)
    started_at = Column(DateTime, nullable=True)
    ended_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id = Column(Integer, primary_key=True, autoincrement=True)
    room_id = Column(Integer, nullable=True, index=True)
    game_id = Column(Integer, nullable=True, index=True)
    user_id = Column(Integer, nullable=True)
    username = Column(String(64), nullable=True)
    message = Column(Text, nullable=False)
    type = Column(String(32), default="text", nullable=False)
    is_mafia_chat = Column(Boolean, default=False, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)
    metadata_json = Column(Text, nullable=True)

class Tournament(Base):
    __tablename__ = "tournaments"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(128), nullable=False)
    host_id = Column(Integer, nullable=False, index=True)
    config_json = Column(Text, nullable=True)      
    participants_json = Column(Text, nullable=True) 
    matches_json = Column(Text, nullable=True)   
    bracket_json = Column(Text, nullable=True)
    status = Column(String(32), default="registration", nullable=False)
    current_round = Column(Integer, default=0, nullable=False)
    winner_id = Column(Integer, nullable=True)
    started_at = Column(DateTime, nullable=True)
    ended_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

class Report(Base):
    __tablename__ = "reports"
    id = Column(Integer, primary_key=True, autoincrement=True)
    reporter_id = Column(Integer, nullable=False)
    reported_id = Column(Integer, nullable=True)
    room_id = Column(Integer, nullable=True)
    game_id = Column(Integer, nullable=True)
    reason = Column(String(64), nullable=False)
    description = Column(Text, nullable=True)
    evidence_json = Column(Text, nullable=True)   
    status = Column(String(32), default="open", nullable=False)
    severity = Column(String(32), default="low", nullable=False)
    resolved_by = Column(Integer, nullable=True)
    resolution_note = Column(Text, nullable=True)
    action_taken = Column(String(64), nullable=True) 
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    resolved_at = Column(DateTime, nullable=True)

class Notification(Base):
    __tablename__ = "notifications"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, nullable=False, index=True)
    type = Column(String(32), nullable=False)
    title = Column(String(128), nullable=True)
    body = Column(Text, nullable=True)
    data_json = Column(Text, nullable=True)
    read = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False

def create_token(payload: Dict[str, Any], expire_hours: int = 24) -> str:
    now = int(time.time())
    payload = {**payload, "iat": now, "exp": now + expire_hours * 3600}
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

def decode_token(token: str) -> Optional[Dict[str, Any]]:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None

def jloads(value, default=None):
    if default is None:
        default = {}
    if value is None:
        return default
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return default

def jdumps(value) -> Optional[str]:
    if value is None:
        return None
    return json.dumps(value, default=str, ensure_ascii=False)

def utcnow() -> datetime:
    return datetime.utcnow()

def ts() -> int:
    return int(time.time())

class WebSocketHub:

    def __init__(self):
        self._users: Dict[int, Set[WebSocket]] = {}
        self._rooms: Dict[int, Set[int]] = {}
        self._games: Dict[int, Set[int]] = {}

    def connect(self, ws: WebSocket, user_id: int, room_id: Optional[int] = None,game_id: Optional[int] = None):
        self._users.setdefault(user_id, set()).add(ws)
        if room_id:
            self._rooms.setdefault(room_id, set()).add(user_id)
        if game_id:
            self._games.setdefault(game_id, set()).add(user_id)

    def disconnect(self, ws: WebSocket, user_id: int, room_id: Optional[int] = None,game_id: Optional[int] = None):
        self._users.get(user_id, set()).discard(ws)
        if room_id:
            self._rooms.get(room_id, set()).discard(user_id)
        if game_id:
            self._games.get(game_id, set()).discard(user_id)

    async def send_to_user(self, user_id: int, message: Dict[str, Any]):
        for ws in list(self._users.get(user_id, set())):
            try:
                await ws.send_json(message)
            except Exception as e:
                log_error("ws_send_user_failed", user_id=user_id, error=str(e))
                self._users.get(user_id, set()).discard(ws)

    async def broadcast_room(self, room_id: int, message: Dict[str, Any],
                             exclude: Optional[int] = None):
        for uid in list(self._rooms.get(room_id, set())):
            if exclude and uid == exclude:
                continue
            await self.send_to_user(uid, message)

    async def broadcast_game(self, game_id: int, message: Dict[str, Any],
                             exclude: Optional[int] = None):
        for uid in list(self._games.get(game_id, set())):
            if exclude and uid == exclude:
                continue
            await self.send_to_user(uid, message)

hub = WebSocketHub()

def rate_limit(key: str, limit: int, window_sec: int = 60) -> bool:
    try:
        current = redis_client.incr(key)
        if current == 1:
            redis_client.expire(key, window_sec)
        return current <= limit
    except Exception as e:
        log_error("rate_limit_redis_failed", error=str(e))
        return True

def init_db():
    Base.metadata.create_all(bind=engine)
    log_event("db_initialized")