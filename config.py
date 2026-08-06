"""Configuration loader for the Premium Session Bot.

Credentials are provided with HARDCODED DEFAULTS below so the bot works on
Render/Docker WITHOUT needing a separate .env file or env vars.
Environment variables (if set) still override the defaults.
"""
import os
from dotenv import load_dotenv

# Load .env if present (e.g. local dev). Optional — not required.
load_dotenv()

# ---------------------------------------------------------------------------
# DEFAULTS (used when no env var / .env is present).
# NOTE: These were set here so deploy works without a .env file.
# IMPORTANT: rotate these in a real deployment.
# ---------------------------------------------------------------------------
_DEF_API_ID = "38174429"
_DEF_API_HASH = "45f03a04bfd3ce9d12c877b4295cf785"
_DEF_BOT_TOKEN = "8894200776:AAG3-ES86IGqM27mI6Hh1hSWprDBUDZjrdU"
_DEF_OWNER_ID = "7929802589"
_DEF_MONGO_URI = "mongodb+srv://royalgamer8285_db_user:rqbZmlORQj7Klnxm@cluster0.2gpgqnq.mongodb.net/?appName=Cluster0"


def get_int(name, default=0):
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


API_ID = get_int("API_ID", int(_DEF_API_ID))
API_HASH = os.getenv("API_HASH", _DEF_API_HASH)
BOT_TOKEN = os.getenv("BOT_TOKEN", _DEF_BOT_TOKEN)
OWNER_ID = get_int("OWNER_ID", int(_DEF_OWNER_ID))

ADMINS = set()
_admins = os.getenv("ADMINS", "")
if _admins:
    for x in _admins.split(","):
        x = x.strip()
        if x.isdigit():
            ADMINS.add(int(x))

MONGO_URI = os.getenv("MONGO_URI", _DEF_MONGO_URI).strip()
MONGO_DB = os.getenv("MONGO_DB", "session_bot") or "session_bot"

MAX_FREE_ACCOUNTS = get_int("MAX_FREE_ACCOUNTS", 3)
SESSION_EXPIRY_DAYS = get_int("SESSION_EXPIRY_DAYS", 0)

# Idle / sleep mode. If no user activity for this many minutes, the bot goes
# into a low-activity "sleep" state (disconnects from Telegram to save
# resources) and auto-wakes when a new message arrives. Set 0 to disable.
IDLE_SLEEP_MINUTES = get_int("IDLE_SLEEP_MINUTES", 10)
# How often the watchdog checks for idle / wakes up, in seconds.
IDLE_CHECK_SECONDS = get_int("IDLE_CHECK_SECONDS", 30)

# Keep-alive for Render free tier. Set KEEPALIVE_URL to your Render service
# public URL (https://your-app.onrender.com) and the bot pings itself
# (plus any extra URLs in KEEPALIVE_EXTRA) every KEEPALIVE_INTERVAL seconds so
# the free service does NOT sleep after 15 min of no traffic.
KEEPALIVE_URL = os.getenv("KEEPALIVE_URL", "").strip()
KEEPALIVE_EXTRA = os.getenv("KEEPALIVE_EXTRA", "").strip()  # comma separated URLs
KEEPALIVE_INTERVAL = get_int("KEEPALIVE_INTERVAL", 300)  # 5 min

BOT_NAME = "Premium Session Bot"

# Path to the isolated TData converter environment (built by setup_tdata_env.sh)
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))


def _find_tdata_python(project_dir):
    """Locate the tdata venv python across common locations (works in dev
    sandboxes and Docker, where the env may live in different folders)."""
    candidates = [
        os.environ.get("TDATA_PYTHON", ""),
        os.path.join(project_dir, "tdata_env", "bin", "python"),
        os.path.join(project_dir, "tdata_env", "Scripts", "python.exe"),
        os.path.join(os.path.dirname(project_dir), "tdata_env", "bin", "python"),
        os.path.join(os.path.dirname(project_dir), "tdata_env", "Scripts", "python.exe"),
        "/app/tdata_env/bin/python",   # Docker default
    ]
    for c in candidates:
        if c and os.path.exists(c):
            return c
    return candidates[1]  # default (may not exist; converter will report it)


TDATA_PYTHON = os.getenv("TDATA_PYTHON", "") or _find_tdata_python(PROJECT_DIR)
TDATA_SCRIPT = os.path.join(PROJECT_DIR, "tdata_converter.py")
TDATA_SHIM = os.path.join(PROJECT_DIR, "tdata_shim")

MISSING = []
if not API_ID:
    MISSING.append("API_ID")
if not API_HASH:
    MISSING.append("API_HASH")
if not BOT_TOKEN:
    MISSING.append("BOT_TOKEN")
if not OWNER_ID:
    MISSING.append("OWNER_ID")


def is_owner(user_id: int) -> bool:
    return int(user_id) == OWNER_ID


def is_admin(user_id: int) -> bool:
    return int(user_id) in ADMINS or is_owner(user_id)


_db_admin_cache = set()


def set_db_admins(ids):
    global _db_admin_cache
    _db_admin_cache = set(ids)


def is_db_admin(user_id: int) -> bool:
    return int(user_id) in _db_admin_cache


def is_authorized(user_id: int) -> bool:
    return is_owner(user_id) or is_admin(user_id) or is_db_admin(user_id)
