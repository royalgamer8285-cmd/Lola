"""Session conversion utilities.

Supported conversions:
  * Pyrogram StringSession  -> Telethon StringSession   (offline, clean)
  * Telethon StringSession  -> Pyrogram StringSession   (needs valid session, gets user info)
  * Telethon session FILE (.session SQLite / tdata) -> Telethon StringSession
  * Telethon StringSession  -> Telethon session FILE (.session SQLite)

NOTE: "T-Data" here refers to a Telethon ".session" SQLite file (the standard
format for telethon-based userbots). Reading the *encrypted* Telegram Desktop
`tdata` folder is intentionally NOT supported - it requires the desktop app key
and is out of scope for safety.
"""
import sqlite3
import os
import base64
import struct

from telethon.sessions import StringSession as TStringSession
from telethon.crypto import AuthKey
import config


# Pyrogram session-string packing formats (see pyrogram.storage.Storage)
PYRO_FORMAT = ">BI?256sQ?"      # dc_id, api_id, test_mode, auth_key, user_id, is_bot
PYRO_OLD_64 = ">B?256sQ?"
PYRO_OLD_32 = ">B?256sI?"


def _pyro_decode(s: str):
    data = base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
    if len(data) == struct.calcsize(PYRO_FORMAT):
        return struct.unpack(PYRO_FORMAT, data)
    if len(data) == struct.calcsize(PYRO_OLD_64):
        dc, tm, auth, uid, bot = struct.unpack(PYRO_OLD_64, data)
        return dc, 0, tm, auth, uid, bot
    if len(data) == struct.calcsize(PYRO_OLD_32):
        dc, tm, auth, uid, bot = struct.unpack(PYRO_OLD_32, data)
        return dc, 0, tm, auth, uid, bot
    raise ValueError("Invalid Pyrogram session string")


def _pyro_encode(dc_id, api_id, auth_key, user_id, is_bot, test_mode=False):
    packed = struct.pack(PYRO_FORMAT, dc_id, api_id, test_mode, auth_key, user_id, is_bot)
    return base64.urlsafe_b64encode(packed).decode().rstrip("=")

# Standard Telegram DC server addresses
SERVERS = {
    1: ("149.154.175.50", 443),
    2: ("149.154.167.51", 443),
    3: ("149.154.175.100", 443),
    4: ("149.154.167.91", 443),
    5: ("91.108.56.130", 443),
}


def _server_for(dc_id):
    return SERVERS.get(dc_id, ("149.154.175.50", 443))


# ---------------------------------------------------------------------------
# Pyrogram StringSession -> Telethon StringSession  (offline)
# ---------------------------------------------------------------------------
def pyro_to_tele(pyro_string: str):
    dc_id, api_id, test_mode, auth_key, user_id, is_bot = _pyro_decode(pyro_string.strip())
    server, port = _server_for(dc_id)
    ts = TStringSession()
    ts.set_dc(dc_id, server, port)
    ts.auth_key = AuthKey(auth_key)
    return ts.save()


# ---------------------------------------------------------------------------
# Telethon StringSession -> Pyrogram StringSession
# Needs to know the user (get_me) so it must connect to Telegram.
# ---------------------------------------------------------------------------
async def tele_to_pyro(tele_string: str, api_id=None, api_hash=None):
    api_id = api_id or config.API_ID
    api_hash = api_hash or config.API_HASH

    ts = TStringSession(tele_string)
    dc_id = ts.dc_id
    auth_key = ts.auth_key.key

    # Connect with telethon to fetch the user info
    from telethon import TelegramClient
    client = TelegramClient(TStringSession(tele_string), api_id, api_hash)
    await client.connect()
    me = await client.get_me()
    await client.disconnect()

    user_id = me.id
    is_bot = bool(getattr(me, "bot", False))
    return _pyro_encode(dc_id, api_id, auth_key, user_id, is_bot)


# ---------------------------------------------------------------------------
# Telethon session file (.session SQLite) -> StringSession
# ---------------------------------------------------------------------------
def session_file_to_string(path: str):
    conn = sqlite3.connect(path)
    cur = conn.execute("SELECT dc_id, server_address, port, auth_key FROM sessions")
    row = cur.fetchone()
    conn.close()
    if not row:
        raise ValueError("No session data found in file")
    dc_id, server_address, port, auth_key = row
    string = TStringSession()
    string.set_dc(dc_id, server_address, port)
    string.auth_key = AuthKey(bytes(auth_key))
    return string.save()


# ---------------------------------------------------------------------------
# Telethon StringSession -> session file (.session SQLite / tdata)
# ---------------------------------------------------------------------------
def string_to_session_file(tele_string: str, path: str):
    ts = TStringSession(tele_string)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS sessions "
        "(dc_id INTEGER PRIMARY KEY, server_address TEXT, port INTEGER, auth_key BLOB)"
    )
    conn.execute(
        "INSERT OR REPLACE INTO sessions VALUES (?,?,?,?)",
        (ts.dc_id, ts.server_address or _server_for(ts.dc_id)[0],
         ts.port or _server_for(ts.dc_id)[1], ts.auth_key.key),
    )
    conn.commit()
    conn.close()
    return path


# ---------------------------------------------------------------------------
# Generic "session string" detector
# ---------------------------------------------------------------------------
def detect_format(session_string: str) -> str:
    """Return 'telethon' | 'pyrogram' | 'unknown'."""
    s = session_string.strip()
    # Telethon strings typically start with '1' followed by base64-like chars
    # Pyrogram strings are plain base64 (no leading '1' rule). Best-effort:
    if s.startswith("1") and len(s) >= 64 and not s[0].isdigit() is False:
        return "telethon"
    # If we can decode via pyrogram packing, it's pyrogram
    try:
        _pyro_decode(s)
        return "pyrogram"
    except Exception:
        pass
    return "unknown"
