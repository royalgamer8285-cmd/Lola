"""Database layer for the Premium Session Bot.

Primary storage is MongoDB. If MONGO_URI is empty / unreachable the bot falls
back to a local JSON file store so it still runs out of the box.
"""
import json
import os
import time
import uuid
import threading
import tempfile

import config

DATA_FILE = os.path.join(os.path.dirname(__file__), "data", "store.json")

_mongo = None
_use_mongo = False
_lock = threading.Lock()


def _get_mongo():
    global _mongo, _use_mongo
    if _mongo is not None:
        return _mongo
    if not config.MONGO_URI:
        return None
    try:
        from pymongo import MongoClient
        _mongo = MongoClient(config.MONGO_URI, serverSelectionTimeoutMS=2500)
        _mongo.admin.command("ping")
        _use_mongo = True
        return _mongo
    except Exception as e:
        print(f"[DB] MongoDB unavailable, using local JSON store: {e}")
        _mongo = None
        _use_mongo = False
        return None


def db_name():
    return config.MONGO_DB


def uses_mongo():
    return _get_mongo() is not None


def _coll(name):
    m = _get_mongo()
    if m is not None:
        return m[db_name()][name]
    return None


def _load_json():
    if not os.path.exists(DATA_FILE):
        return {"accounts": {}, "admins": [], "premium": [], "backup": [], "settings": {}}
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"accounts": {}, "admins": [], "premium": [], "backup": [], "settings": {}}


def _save_json(data):
    os.makedirs(os.path.dirname(DATA_FILE), exist_ok=True)
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, default=str)


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------
def add_account(account: dict) -> str:
    account.setdefault("added_at", time.time())
    account.setdefault("account_id", uuid.uuid4().hex[:10])
    c = _coll("accounts")
    if c is not None:
        c.replace_one({"session_string": account["session_string"]}, account, upsert=True)
        return str(account["session_string"])
    data = _load_json()
    data["accounts"][str(account["session_string"])] = account
    _save_json(data)
    return str(account["session_string"])


def get_accounts(user_id=None):
    c = _coll("accounts")
    if c is not None:
        q = {"user_id": int(user_id)} if user_id is not None else {}
        return list(c.find(q))
    data = _load_json()
    accs = list(data["accounts"].values())
    if user_id is not None:
        accs = [a for a in accs if int(a.get("user_id", 0)) == int(user_id)]
    return accs


def get_account(session_string: str):
    c = _coll("accounts")
    if c is not None:
        return c.find_one({"session_string": session_string})
    data = _load_json()
    return data["accounts"].get(session_string)


def get_account_by_id(account_id: str):
    c = _coll("accounts")
    if c is not None:
        return c.find_one({"account_id": account_id})
    data = _load_json()
    for a in data["accounts"].values():
        if a.get("account_id") == account_id:
            return a
    return None


def get_account_by_phone(phone: str):
    c = _coll("accounts")
    if c is not None:
        return c.find_one({"phone": phone})
    data = _load_json()
    for a in data["accounts"].values():
        if a.get("phone") == phone:
            return a
    return None


def delete_account(session_string: str):
    c = _coll("accounts")
    if c is not None:
        c.delete_one({"session_string": session_string})
        return
    data = _load_json()
    data["accounts"].pop(session_string, None)
    _save_json(data)


def delete_account_by_id(account_id: str):
    acc = get_account_by_id(account_id)
    if acc:
        delete_account(acc["session_string"])


def count_accounts(user_id):
    c = _coll("accounts")
    if c is not None:
        return c.count_documents({"user_id": int(user_id)})
    data = _load_json()
    return sum(1 for a in data["accounts"].values() if int(a.get("user_id", 0)) == int(user_id))


def all_accounts():
    return get_accounts()


def update_account(account_id, updates: dict):
    c = _coll("accounts")
    if c is not None:
        c.update_one({"account_id": account_id}, {"$set": updates})
        return
    data = _load_json()
    for a in data["accounts"].values():
        if a.get("account_id") == account_id:
            a.update(updates)
    _save_json(data)


# ---------------------------------------------------------------------------
# Admins
# ---------------------------------------------------------------------------
def get_db_admins():
    c = _coll("admins")
    if c is not None:
        return [d["user_id"] for d in c.find({}, {"user_id": 1})]
    data = _load_json()
    return data.get("admins", [])


def add_db_admin(user_id):
    c = _coll("admins")
    if c is not None:
        c.update_one({"user_id": int(user_id)}, {"$set": {"user_id": int(user_id)}}, upsert=True)
        return
    data = _load_json()
    if int(user_id) not in data.get("admins", []):
        data["admins"].append(int(user_id))
    _save_json(data)


def remove_db_admin(user_id):
    c = _coll("admins")
    if c is not None:
        c.delete_one({"user_id": int(user_id)})
        return
    data = _load_json()
    if int(user_id) in data.get("admins", []):
        data["admins"].remove(int(user_id))
    _save_json(data)


def refresh_admin_cache():
    config.set_db_admins(get_db_admins())


# ---------------------------------------------------------------------------
# Premium users
# ---------------------------------------------------------------------------
def add_premium(user_id):
    c = _coll("premium")
    if c is not None:
        c.update_one({"user_id": int(user_id)}, {"$set": {"user_id": int(user_id)}}, upsert=True)
        return
    data = _load_json()
    if int(user_id) not in data.get("premium", []):
        data["premium"].append(int(user_id))
    _save_json(data)


def remove_premium(user_id):
    c = _coll("premium")
    if c is not None:
        c.delete_one({"user_id": int(user_id)})
        return
    data = _load_json()
    if int(user_id) in data.get("premium", []):
        data["premium"].remove(int(user_id))
    _save_json(data)


def is_premium(user_id):
    c = _coll("premium")
    if c is not None:
        return c.find_one({"user_id": int(user_id)}) is not None
    data = _load_json()
    return int(user_id) in data.get("premium", [])


def premium_list():
    c = _coll("premium")
    if c is not None:
        return [d["user_id"] for d in c.find({}, {"user_id": 1})]
    data = _load_json()
    return data.get("premium", [])


# ---------------------------------------------------------------------------
# User settings (alert toggle etc.)
# ---------------------------------------------------------------------------
def get_settings(user_id, default=None):
    c = _coll("settings")
    if c is not None:
        doc = c.find_one({"user_id": int(user_id)})
        return doc or {"user_id": int(user_id)}
    data = _load_json()
    return data.get("settings", {}).get(str(user_id), {})


def set_setting(user_id, key, value):
    c = _coll("settings")
    if c is not None:
        c.update_one(
            {"user_id": int(user_id)},
            {"$set": {key: value, "user_id": int(user_id)}},
            upsert=True,
        )
        return
    data = _load_json()
    data.setdefault("settings", {}).setdefault(str(user_id), {})[key] = value
    _save_json(data)


# ---------------------------------------------------------------------------
# Backup
# ---------------------------------------------------------------------------
def save_backup(payload: dict):
    payload.setdefault("ts", time.time())
    c = _coll("backup")
    if c is not None:
        c.insert_one(payload)
        return
    data = _load_json()
    data["backup"].append(payload)
    if len(data["backup"]) > 500:
        data["backup"] = data["backup"][-500:]
    _save_json(data)


def latest_backup():
    c = _coll("backup")
    if c is not None:
        doc = c.find_one(sort=[("ts", -1)])
        return doc
    data = _load_json()
    b = data.get("backup", [])
    return b[-1] if b else None


def dump_to_file() -> str:
    """Export the whole DB (accounts, admins, premium) to a JSON file for download."""
    payload = {
        "bot": config.BOT_NAME,
        "exported_at": time.time(),
        "accounts": all_accounts(),
        "db_admins": get_db_admins(),
        "premium": premium_list(),
    }
    tmp = tempfile.mktemp(suffix=".json")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, default=str)
    return tmp


def dump_sessions_txt() -> str:
    """Export all sessions as a .txt file (library|phone|name|session per line)."""
    tmp = tempfile.mktemp(suffix=".txt")
    with open(tmp, "w", encoding="utf-8") as f:
        for a in all_accounts():
            f.write(
                f"{a.get('library','telethon')}|{a.get('phone','?')}|"
                f"{a.get('name','?')}|{a.get('session_string','')}\n"
            )
    return tmp
