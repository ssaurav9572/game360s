from __future__ import annotations
import secrets
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session
from config import JWT_EXPIRE_HOURS, GUEST_EXPIRE_HOURS, RATE_LIMIT_LOGIN
from utils import (User, get_db, hash_password, verify_password, create_token,rate_limit, utcnow, 
                   jloads, jdumps, log_event, log_error)

router = APIRouter(prefix="/auth")

class RegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    display_name: Optional[str] = None

class LoginIn(BaseModel):
    username: str
    password: str

class GuestIn(BaseModel):
    display_name: str = Field(min_length=2, max_length=32)

class TokenOut(BaseModel):
    token: str
    token_type: str = "bearer"
    user_id: int
    username: str
    display_name: str
    is_guest: bool
    rating: int

class ProfileOut(BaseModel):
    user_id: int
    username: str
    display_name: str
    email: Optional[str]
    is_guest: bool
    rating: int
    avatar: Optional[str]
    status: str
    settings: dict
    achievements: dict
    stats: dict

@router.post("/register", response_model=TokenOut, status_code=201)
def register(payload: RegisterIn, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "unknown"
    if not rate_limit(f"register:{ip}", RATE_LIMIT_LOGIN):
        raise HTTPException(429, "Too many attempts. Try later.")
    if db.query(User).filter_by(username=payload.username).first():
        raise HTTPException(409, "Username already taken.")
    if db.query(User).filter_by(email=payload.email).first():
        raise HTTPException(409, "Email already registered.")
    user = User(username=payload.username,email=payload.email,password_hash=hash_password(payload.password),
        is_guest=False,display_name=payload.display_name or payload.username,status="online",
        last_login=utcnow(),last_ip=ip,settings_json=jdumps({"theme": "dark", "sound": True}),
        friends_json=jdumps([]),blocklist_json=jdumps([]),achievements_json=jdumps({}),
        stats_json=jdumps({
            "games": 0, "wins": 0, "losses": 0,
            "as_mafia": 0, "as_town": 0,
            "wins_as_mafia": 0, "wins_as_town": 0,
        }),
        history_json=jdumps([]),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_token(
        {"sub": str(user.id), "username": user.username, "is_guest": False},
        expire_hours=JWT_EXPIRE_HOURS,
    )
    log_event("user_registered", user_id=user.id, username=user.username, ip=ip)
    return TokenOut(token=token, user_id=user.id, username=user.username,display_name=user.display_name, is_guest=False, rating=user.rating)

@router.post("/login", response_model=TokenOut)
def login(payload: LoginIn, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "unknown"
    if not rate_limit(f"login:{ip}", RATE_LIMIT_LOGIN):
        raise HTTPException(429, "Too many attempts. Try later.")
    user = db.query(User).filter_by(username=payload.username).first()
    if not user or not user.password_hash:
        raise HTTPException(401, "Invalid credentials.")
    if user.is_banned:
        raise HTTPException(403, f"Account banned: {user.ban_reason}")
    if not verify_password(payload.password, user.password_hash):
        log_error("login_failed_bad_password", username=payload.username, ip=ip)
        raise HTTPException(401, "Invalid credentials.")
    user.last_login = utcnow()
    user.last_ip = ip
    user.status = "online"
    db.commit()
    token = create_token(
        {"sub": str(user.id), "username": user.username, "is_guest": user.is_guest},
        expire_hours=JWT_EXPIRE_HOURS if not user.is_guest else GUEST_EXPIRE_HOURS,
    )
    log_event("user_logged_in", user_id=user.id, username=user.username, ip=ip)
    return TokenOut(token=token, user_id=user.id, username=user.username,display_name=user.display_name, is_guest=user.is_guest, rating=user.rating)

@router.post("/guest", response_model=TokenOut, status_code=201)
def guest_login(payload: GuestIn, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "unknown"
    guest_name = f"Guest-{secrets.token_hex(3)}"
    user = User(username=guest_name,email=None,password_hash=None,is_guest=True,display_name=payload.display_name,
        status="online",last_login=utcnow(),last_ip=ip,settings_json=jdumps({"theme": "dark", "sound": True}),
        friends_json=jdumps([]),blocklist_json=jdumps([]),achievements_json=jdumps({}),
        stats_json=jdumps({"games": 0, "wins": 0, "losses": 0}),history_json=jdumps([]))
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_token(
        {"sub": str(user.id), "username": user.username, "is_guest": True},
        expire_hours=GUEST_EXPIRE_HOURS,
    )
    log_event("guest_created", user_id=user.id, display_name=user.display_name, ip=ip)
    return TokenOut(token=token, user_id=user.id, username=user.username,display_name=user.display_name, is_guest=True, rating=user.rating)

@router.get("/me", response_model=ProfileOut)
def get_me(request: Request, db: Session = Depends(get_db)):
    user = request.state.user
    if user is None:
        raise HTTPException(401, "Not authenticated")
    return ProfileOut(user_id=user.id, username=user.username, display_name=user.display_name,
        email=user.email, is_guest=user.is_guest, rating=user.rating,avatar=user.avatar, status=user.status,
        settings=jloads(user.settings_json, {}),achievements=jloads(user.achievements_json, {}),
        stats=jloads(user.stats_json, {}))

@router.post("/logout")
def logout(request: Request, db: Session = Depends(get_db)):
    user = request.state.user
    if user:
        user.status = "offline"
        db.commit()
        log_event("user_logged_out", user_id=user.id)
    return {"ok": True}

@router.put("/settings")
def update_settings(settings: dict, request: Request,
                    db: Session = Depends(get_db)):
    user = request.state.user
    if not user:
        raise HTTPException(401, "Not authenticated")
    current = jloads(user.settings_json, {})
    current.update(settings)
    user.settings_json = jdumps(current)
    db.commit()
    log_event("user_settings_updated", user_id=user.id)
    return {"ok": True, "settings": current}

def build_current_user_dep(decode_fn):
    def _dep(request: Request, db: Session = Depends(get_db)) -> Optional[User]:
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return None
        token = auth.split(" ", 1)[1]
        payload = decode_fn(token)
        if not payload:
            return None
        uid = int(payload.get("sub", 0))
        return db.query(User).filter_by(id=uid).first()
    return _dep