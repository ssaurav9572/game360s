import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
APP_NAME = "Mafia Backend"
APP_VERSION = "1.0.0"
APP_ENV = os.getenv("APP_ENV", "development")
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8000"))
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "mysql+pymysql://mafia:mafia_pass@localhost:3306/mafia?charset=utf8mb4",
)
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
DB_POOL_SIZE = 10
DB_MAX_OVERFLOW = 20
DB_POOL_RECYCLE = 3600
JWT_SECRET = os.getenv("JWT_SECRET", "change-me-mafia-super-secret-9f3k2l9a8s2")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = int(os.getenv("JWT_EXPIRE_HOURS", "24"))
GUEST_EXPIRE_HOURS = int(os.getenv("GUEST_EXPIRE_HOURS", "12"))
ROOM_TOKEN_EXPIRE_HOURS = 6
CORS_ORIGINS = ["*"]
ROLES = {
    "mafia":      {"team": "mafia", "color": "#e74c3c", "icon": "🔪", "action": "kill"},
    "godfather":  {"team": "mafia", "color": "#c0392b", "icon": "👑", "action": "kill"},
    "silencer":   {"team": "mafia", "color": "#8e44ad", "icon": "🤫", "action": "silence"},
    "detective":  {"team": "town",  "color": "#3498db", "icon": "🔍", "action": "investigate"},
    "doctor":     {"team": "town",  "color": "#2ecc71", "icon": "💊", "action": "protect"},
    "citizen":    {"team": "town",  "color": "#95a5a6", "icon": "👤", "action": None},
}

ROLE_DISTRIBUTION = {
    4:  ["mafia", "detective", "citizen", "citizen"],
    5:  ["mafia", "detective", "doctor", "citizen", "citizen"],
    6:  ["mafia", "detective", "doctor", "citizen", "citizen", "citizen"],
    7:  ["mafia", "mafia", "detective", "doctor", "citizen", "citizen", "citizen"],
    8:  ["godfather", "mafia", "detective", "doctor", "citizen", "citizen", "citizen", "citizen"],
    9:  ["godfather", "mafia", "detective", "doctor", "citizen", "citizen", "citizen", "citizen", "citizen"],
    10: ["godfather", "mafia", "silencer", "detective", "doctor", "citizen", "citizen", "citizen", "citizen", "citizen"],
    11: ["godfather", "mafia", "silencer", "detective", "doctor", "citizen", "citizen", "citizen", "citizen", "citizen", "citizen"],
    12: ["godfather", "mafia", "silencer", "mafia", "detective", "doctor", "citizen", "citizen", "citizen", "citizen", "citizen", "citizen"],
}

PHASE_DURATIONS = {
    "lobby": 0,
    "night": 30,
    "day_discussion": 90,
    "voting": 30,
    "results": 10,
    "game_over": 0,
}

STUN_SERVERS = ["stun:stun.l.google.com:19302", "stun:stun1.l.google.com:19302"]
TURN_SERVERS = [{
    "urls": os.getenv("TURN_URL", "turn:turn.example.com:3478"),
    "username": os.getenv("TURN_USER", "mafia"),
    "credential": os.getenv("TURN_CRED", "change-me"),
}]
WEBRTC_ICE_TRANSPORT_POLICY = "all"  # or "relay" for TURN-only
ROOM_CODE_LENGTH = 6
MAX_PLAYERS = 12
MIN_PLAYERS = 4
ROOM_PASSWORD_MIN_LEN = 4
RATE_LIMIT_LOGIN = 5
RATE_LIMIT_API = 120
RATE_LIMIT_CHAT = 30
RATE_LIMIT_WS_MSG = 60
BOT_NAME_PREFIX = "Bot"
BOT_DECISION_DELAY_MS = (400, 1500)
BOT_REACTION_DELAY_MS = (200, 800)
BANNED_WORDS = ["racist1", "racist2"]
REPORT_REASONS = ["cheating", "abuse", "spam", "exploit", "other"]
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
LOG_DIR = BASE_DIR / "logs"
LOG_FILE = LOG_DIR / "mafia.log"
LOG_MAX_BYTES = 10 * 1024 * 1024
LOG_BACKUP_COUNT = 7
REDIS_KEY_WS_PRESENCE = "mafia:presence:{user_id}"
REDIS_KEY_ROOM_STATE  = "mafia:room:{room_id}:state"
REDIS_KEY_GAME_STATE  = "mafia:game:{game_id}:state"
REDIS_KEY_MM_QUEUE    = "mafia:mm:queue"
REDIS_KEY_RATE        = "mafia:rate:{key}:{minute}"
REDIS_KEY_ONLINE      = "mafia:online"
ACHIEVEMENTS = {
    "first_win":     {"name": "First Win",       "icon": "🏆", "desc": "Win your first game"},
    "mafia_master":  {"name": "Mafia Master",    "icon": "🔪", "desc": "Win 10 games as Mafia"},
    "town_hero":     {"name": "Town Hero",       "icon": "🛡️", "desc": "Win 10 games as Town"},
    "sharp_eye":     {"name": "Sharp Eye",       "icon": "🔍", "desc": "Correctly identify 5 Mafia as Detective"},
    "lifesaver":     {"name": "Lifesaver",       "icon": "💊", "desc": "Save 5 lives as Doctor"},
    "veteran":       {"name": "Veteran",         "icon": "🎖️", "desc": "Play 50 games"},
    "tournament_champ": {"name": "Champion",     "icon": "👑", "desc": "Win a tournament"},
}
THEMES = {
    "dark": {
        "bg": "#0f1115", "surface": "#1a1d24", "primary": "#e74c3c",
        "text": "#f5f5f5", "muted": "#9aa0a6", "border": "#2a2e36",
        "success": "#2ecc71", "warning": "#f39c12", "danger": "#e74c3c",
    },
    "light": {
        "bg": "#f5f6fa", "surface": "#ffffff", "primary": "#c0392b",
        "text": "#2c3e50", "muted": "#7f8c8d", "border": "#e1e4e8",
        "success": "#27ae60", "warning": "#e67e22", "danger": "#c0392b",
    },
}