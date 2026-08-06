"""Standalone TData <-> Telethon session converter.

Runs in the isolated `tdata_env` virtualenv (Python 3.9-3.11 + telethon 1.24
+ opentele). The main bot shells out to this script via config.TDATA_PYTHON.

Usage:
  python tdata_converter.py to_tdata   <session_string> <output_tdata_dir>
  python tdata_converter.py to_session <tdata_dir>     <output_session_file>

to_tdata   : needs the account ONLINE (fetches user info) -> connects to Telegram.
to_session : works offline (tdata already stores user id).

The tdata folder is zipped by the caller if needed.
"""
import sys
import os
import json

# imghdr was removed in Python 3.13 but old telethon needs it.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tdata_shim"))

from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.crypto import AuthKey
from opentele.api import API, UseCurrentSession
from opentele.td import TDesktop

API_ID = int(os.getenv("API_ID", "0"))
API_HASH = os.getenv("API_HASH", "")

SERVERS = {
    1: ("149.154.175.50", 443),
    2: ("149.154.167.51", 443),
    3: ("149.154.175.100", 443),
    4: ("149.154.167.91", 443),
    5: ("91.108.56.130", 443),
}
DEFAULT_SERVER = ("149.154.175.50", 443)


def _endpoint(dc_id):
    return SERVERS.get(dc_id, DEFAULT_SERVER)


async def to_tdata(session_string, out_dir):
    client = TelegramClient(StringSession(session_string), API_ID, API_HASH,
                            connection_retries=None)
    await client.connect()
    if not await client.is_user_authorized():
        await client.disconnect()
        return {"ok": False, "error": "Session is not authorized"}
    me = await client.get_me()
    try:
        tdesk = await client.ToTDesktop(flag=UseCurrentSession)
        tdesk.SaveTData(out_dir)
    finally:
        await client.disconnect()
    return {
        "ok": True,
        "out_dir": out_dir,
        "name": (me.first_name or "") + (" " + me.last_name if me.last_name else ""),
        "id": me.id,
        "phone": me.phone,
    }


def _find_tdata_root(tdata_dir):
    """Locate the actual tdata root inside an extracted upload.

    A tdata folder is identified by a `key_datas` file (or `key_data1` /
    `key_data0`). Zips sometimes wrap the files in a subfolder, so we search
    recursively and return the directory containing the key file.
    """
    if os.path.isfile(os.path.join(tdata_dir, "key_datas")):
        return tdata_dir
    for root, dirs, files in os.walk(tdata_dir):
        for f in files:
            if f in ("key_datas", "key_data0", "key_data1"):
                return root
    return None


async def to_session(tdata_dir, out_session_file):
    """Read the auth key + DC from a tdata folder and build a Telethon
    session string. Works fully OFFLINE (no Telegram connection needed).
    """
    root = _find_tdata_root(tdata_dir)
    if not root:
        return {"ok": False,
                "error": "No tdata found: could not locate 'key_datas' file in the uploaded "
                         "archive. Make sure the zip contains the tdata folder "
                         "(with key_datas + account data files)."}
    try:
        tdesk = TDesktop(root)
        if not tdesk.isLoaded():
            return {"ok": False,
                    "error": "Could not read tdata folder (corrupted, or the tdata is "
                             "protected with a passcode). Is it a valid Telegram Desktop "
                             "tdata folder?"}
        acc = tdesk.mainAccount
        auth_key = acc.authKey.key
        dc_id = int(acc.MainDcId)
    except Exception as e:
        return {"ok": False, "error": f"TData parse error: {e}"}

    ip, port = _endpoint(dc_id)
    string = StringSession()
    string.set_dc(dc_id, ip, port)
    string.auth_key = AuthKey(auth_key)
    ss = string.save()
    with open(out_session_file, "w", encoding="utf-8") as f:
        f.write(ss)
    return {
        "ok": True,
        "session": ss,
        "session_file": out_session_file,
        "user_id": int(getattr(acc, "UserId", 0)),
        "dc_id": dc_id,
    }


async def main():
    import asyncio
    if len(sys.argv) < 4:
        print(json.dumps({"ok": False, "error": "bad args"}))
        return
    mode = sys.argv[1]
    if mode == "to_tdata":
        res = await to_tdata(sys.argv[2], sys.argv[3])
    elif mode == "to_session":
        res = await to_session(sys.argv[2], sys.argv[3])
    else:
        res = {"ok": False, "error": "unknown mode"}
    print(json.dumps(res))


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
