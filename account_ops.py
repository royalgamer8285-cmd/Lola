"""Operations performed on a stored Telegram account using its session string.

All functions here accept a Telethon session string and perform a live action.
Every function manages its own TelegramClient lifecycle (connect + disconnect)
so it can be called independently.
"""
from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.tl.functions import account as account_fn, auth as auth_fn
import config


async def _client(session_string):
    client = TelegramClient(StringSession(session_string), config.API_ID, config.API_HASH,
                            connection_retries=None)
    await client.connect()
    return client


# ---------------------------------------------------------------------------
# Status / spam check
# ---------------------------------------------------------------------------
async def check_account(session_string):
    client = await _client(session_string)
    try:
        if not await client.is_user_authorized():
            return {"ok": False, "reason": "Session not authorized / logged out"}
        me = await client.get_me()
        flags = []
        if getattr(me, "restricted", False):
            flags.append("⚠️ restricted/banned")
        if getattr(me, "verified", False):
            flags.append("✅ verified")
        if getattr(me, "premium", False):
            flags.append("⭐ premium")
        return {
            "ok": True,
            "name": (me.first_name or "") + (" " + me.last_name if me.last_name else ""),
            "phone": me.phone,
            "id": me.id,
            "dc": client.session.dc_id,
            "flags": flags or ["No restrictions"],
            "twofa": None,
        }
    except Exception as e:
        return {"ok": False, "reason": str(e)}
    finally:
        await client.disconnect()


# ---------------------------------------------------------------------------
# 2-step verification (2FA)
# ---------------------------------------------------------------------------
async def set_2fa(session_string, current_password, new_password, hint=""):
    """Enable / change / disable 2FA via Telethon's edit_2fa helper.

    - To enable: current_password=None, new_password=set.
    - To change: current_password + new_password both set.
    - To disable: current_password set, new_password=None.
    """
    client = await _client(session_string)
    try:
        await client.edit_2fa(
            current_password=current_password or None,
            new_password=new_password or None,
            hint=hint or None,
        )
        return True
    finally:
        await client.disconnect()


async def get_2fa_state(session_string):
    client = await _client(session_string)
    try:
        from telethon.tl.functions.account import GetPassword
        pwd = await client(GetPassword())
        return bool(pwd.has_password)
    except Exception:
        return None
    finally:
        await client.disconnect()


# ---------------------------------------------------------------------------
# Kill / terminate sessions
# ---------------------------------------------------------------------------
async def list_sessions(session_string):
    """Return list of active authorizations for the account."""
    client = await _client(session_string)
    try:
        res = await client(account_fn.GetAuthorizations())
        out = []
        for a in res.authorizations:
            out.append({
                "hash": a.hash,
                "current": a.current,
                "device": a.device_model or "?",
                "platform": a.platform or "?",
                "app": a.app_name or "?",
                "country": a.country or "?",
                "date": a.date_created,
                "official": a.official_app,
                "trusted": getattr(a, "password_pending", False),
            })
        return out
    finally:
        await client.disconnect()


async def terminate_others(session_string):
    """Terminate every session except the current one (keeps this bot session)."""
    client = await _client(session_string)
    try:
        res = await client(account_fn.GetAuthorizations())
        current_hash = None
        for a in res.authorizations:
            if a.current:
                current_hash = a.hash
        killed = 0
        for a in res.authorizations:
            if not a.current:
                try:
                    await client(auth_fn.ResetAuthorization(hash=a.hash))
                    killed += 1
                except Exception:
                    pass
        return killed
    finally:
        await client.disconnect()


async def kill_session(session_string, target_hash=None):
    """Kill one session by hash, or reset ALL sessions (log out everywhere)."""
    client = await _client(session_string)
    try:
        if target_hash is None:
            # Reset all authorizations on this account (logs out current too)
            await client(auth_fn.ResetAuthorizations())
            return "all"
        await client(auth_fn.ResetAuthorization(hash=target_hash))
        return "one"
    finally:
        await client.disconnect()


async def log_out(session_string):
    """Fully log out this account (kills the session)."""
    client = await _client(session_string)
    try:
        await client.log_out()
        return True
    finally:
        await client.disconnect()


# ---------------------------------------------------------------------------
# Delete chats
# ---------------------------------------------------------------------------
async def delete_chats(session_string, confirm=("all",)):
    """Delete every dialog (chats, groups, channels, saved messages)."""
    client = await _client(session_string)
    deleted = 0
    errors = 0
    try:
        async for dialog in client.iter_dialogs():
            try:
                await client.delete_dialog(dialog.id)
                deleted += 1
            except Exception:
                errors += 1
        return {"deleted": deleted, "errors": errors}
    finally:
        await client.disconnect()


# ---------------------------------------------------------------------------
# Get OTP (send a fresh login code to the account's phone)
# ---------------------------------------------------------------------------
async def send_otp(phone):
    """Send a new login code to the phone (independent of stored session)."""
    client = TelegramClient(StringSession(), config.API_ID, config.API_HASH,
                            connection_retries=None)
    await client.connect()
    try:
        sent = await client.send_code_request(phone)
        return {
            "ok": True,
            "phone": phone,
            "phone_code_hash": sent.phone_code_hash,
            "next_code_timeout": sent.timeout,
        }
    finally:
        await client.disconnect()
