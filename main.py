"""Premium Session Bot - main entry point.

Full-featured Telegram session manager:
add/login, my accounts, get otp, export/import, session<->txt, 2FA
enable/disable/change, kill/terminate sessions, delete chats, spam checker,
session<->tdata, remove account, alert settings, admin/users, DB backup.

Run:  python main.py
"""
import asyncio
import io
import os
import time
import uuid
import zipfile
import subprocess
import tempfile
from datetime import datetime

from telethon import TelegramClient, events, Button
from telethon.sessions import StringSession
from telethon.errors import (
    PhoneCodeInvalidError,
    PhoneCodeExpiredError,
    SessionPasswordNeededError,
    PhoneNumberInvalidError,
)

import config
import database as db
import account_ops as ops

state = {}
_login_clients = {}

# Idle / sleep-mode tracking
_last_activity = time.time()
_idle_sleeping = False


def short_id():
    return uuid.uuid4().hex[:10]


def fmt_phone(p):
    p = str(p).strip().replace(" ", "").replace("-", "").replace("+", "")
    return "+" + p if p else p


def mask_session(s):
    if len(s) <= 16:
        return "****"
    return s[:8] + "…" + s[-8:]


def authorized(user_id):
    return config.is_authorized(user_id)


def mark_activity():
    global _last_activity, _idle_sleeping
    _last_activity = time.time()
    # waking up if we were sleeping
    if _idle_sleeping:
        _idle_sleeping = False
        print("[idle] activity detected -> waking up")
        if not bot.is_connected():
            try:
                bot.loop.create_task(_reconnect_now())
            except Exception:
                pass


async def _reconnect_now():
    try:
        await bot.connect()
        print("[idle] reconnected to Telegram")
    except Exception as e:
        print(f"[idle] reconnect failed: {e}")


def can_manage(acc, uid):
    return int(acc.get("user_id", 0)) == int(uid) or config.is_admin(uid)


# ---------------------------------------------------------------------------
# Menus
# ---------------------------------------------------------------------------
def main_menu():
    return [
        [Button.inline("➕ Add Account", b"m:add"),
         Button.inline("👤 My Accounts", b"m:list")],
        [Button.inline("🔑 Get OTP", b"m:otp"),
         Button.inline("📥 Import Session", b"m:import")],
        [Button.inline("📄 Session→TXT", b"m:s2t"),
         Button.inline("📄 TXT→Session", b"m:t2s")],
        [Button.inline("📁 Session→TData", b"m:s2td"),
         Button.inline("📁 TData→Session", b"m:td2s")],
        [Button.inline("🕵️ Spam Checker", b"m:spam")],
        [Button.inline("🔐 2FA Panel", b"m:2fa"),
         Button.inline("⚙️ Alert Settings", b"m:alerts")],
        [Button.inline("👑 Admin / Users", b"m:admin"),
         Button.inline("🗄️ DB Backup", b"m:db")],
        [Button.inline("ℹ️ Help", b"m:help")],
    ]


WELCOME = (
    f"👋 Welcome to <b>{config.BOT_NAME}</b>!\n\n"
    "Manage your Telegram accounts securely — sessions, OTP, 2FA, sessions↔tdata, "
    "spam checks and more.\n\nUse the buttons below 👇"
)

HELP = (
    "ℹ️ <b>Commands & Features</b>\n\n"
    "➕ <b>Add Account</b> — phone + OTP login, session saved.\n"
    "👤 <b>My Accounts</b> — list stored accounts; tap one for all actions "
    "(export, 2FA, kill/terminate, delete chats, spam check, tdata, remove).\n"
    "🔑 <b>Get OTP</b> — send a fresh login code to an account's phone.\n"
    "📥 <b>Import Session</b> — paste a session string to add it.\n"
    "📄 <b>Session→TXT / TXT→Session</b> — backup/restore sessions via txt.\n"
    "📁 <b>Session→TData / TData→Session</b> — convert with Telegram Desktop "
    "tdata (needs isolated env).\n"
    "🕵️ <b>Spam Checker</b> — check all your accounts' status.\n"
    "🔐 <b>2FA Panel</b> — enable / disable / change 2-step verification.\n"
    "💥 <b>Kill / Terminate</b> — kill a session or terminate all other sessions.\n"
    "🧹 <b>Delete Chats</b> — delete every chat/group of an account.\n"
    "⚙️ <b>Alert Settings</b> — get notified if a session gets terminated.\n"
    "👑 <b>Admin / Users</b> — owner adds/removes admin users.\n"
    "🗄️ <b>DB Backup</b> — download the whole database as a file.\n\n"
    "⚠️ Sessions give full account access. Keep them private."
)


def account_menu(acc):
    aid = acc["account_id"]
    name = acc.get("name", "?")
    phone = acc.get("phone", "?")
    lib = acc.get("library", "telethon")
    return [
        [Button.inline("🔑 Export Session", f"a:view:{aid}".encode())],
        [Button.inline("🔑 Get OTP", f"a:otp:{aid}".encode()),
         Button.inline("🕵️ Spam Check", f"a:spam:{aid}".encode())],
        [Button.inline("🔐 Enable 2FA", f"a:2fa:{aid}:enable".encode()),
         Button.inline("🔓 Disable 2FA", f"a:2fa:{aid}:disable".encode())],
        [Button.inline("🔄 Change 2FA", f"a:2fa:{aid}:change".encode())],
        [Button.inline("💥 Kill Session", f"a:kill:{aid}".encode()),
         Button.inline("🔁 Terminate Others", f"a:term:{aid}".encode())],
        [Button.inline("🧹 Delete Chats", f"a:delchat:{aid}".encode())],
        [Button.inline("📁 Session→TData", f"a:tdata:{aid}".encode())],
        [Button.inline("🗑 Remove Account", f"a:remove:{aid}".encode())],
        [Button.inline("◀️ Back", b"m:list")],
    ]


def acc_summary(acc):
    return (f"👤 <b>{acc.get('name','?')}</b>\n"
            f"Telegram ID: <code>{acc.get('telegram_id','?')}</code>\n"
            f"Phone: <code>{acc.get('phone','?')}</code>\n"
            f"Library: <b>{acc.get('library','telethon')}</b>\n"
            f"Added: <code>{datetime.fromtimestamp(acc.get('added_at',0)).strftime('%Y-%m-%d %H:%M')}</code>")


# ---------------------------------------------------------------------------
bot = TelegramClient(StringSession(), config.API_ID, config.API_HASH, connection_retries=None)


@bot.on(events.NewMessage(pattern=r"^/start$"))
async def start(event):
    print(f"[LOG] /start received from {event.sender_id}")
    mark_activity()
    if not authorized(event.sender_id):
        await event.reply("⛔ You are <b>not authorized</b>. Contact the owner.")
        return
    await event.reply(WELCOME, buttons=main_menu())


@bot.on(events.NewMessage(pattern=r"^/help$"))
async def help_cmd(event):
    if authorized(event.sender_id):
        await event.reply(HELP, buttons=[[Button.inline("◀️ Menu", b"m:home")]])


# ---------------------------------------------------------------------------
# Callback dispatcher
# ---------------------------------------------------------------------------
@bot.on(events.CallbackQuery)
async def on_cb(event):
    uid = event.sender_id
    if not authorized(uid):
        await event.answer("⛔ Not authorized", alert=True)
        return
    mark_activity()
    data = event.data.decode()

    if data.startswith("m:"):
        await handle_menu(event, data[2:], uid)
    elif data.startswith("a:"):
        await handle_account_cb(event, data[2:], uid)
    elif data.startswith("al:"):
        await handle_alert_cb(event, data, uid)
    elif data.startswith("adm:"):
        await handle_admin_cb(event, data, uid)
    else:
        await event.answer("Unknown action", alert=True)


async def handle_menu(event, key, uid):
    if key == "home":
        await event.edit(WELCOME, buttons=main_menu())
    elif key == "help":
        await event.edit(HELP, buttons=[[Button.inline("◀️ Menu", b"m:home")]])
    elif key == "add":
        state[uid] = {"phase": "phone"}
        await event.edit("📱 <b>Add Account</b>\n\nSend your phone number in "
                         "international format, e.g. <code>+911234567890</code>",
                         buttons=[Button.inline("◀️ Cancel", b"m:home")])
    elif key == "list":
        await show_my_accounts(event, uid)
    elif key == "otp":
        state[uid] = {"phase": "otp"}
        await event.edit("🔑 <b>Get OTP</b>\n\nSend the <b>phone number</b> of "
                         "the account to send a fresh login code to:\n"
                         "e.g. <code>+911234567890</code>",
                         buttons=[Button.inline("◀️ Cancel", b"m:home")])
    elif key == "import":
        state[uid] = {"phase": "import"}
        await event.edit("📥 <b>Import Session</b>\n\nSend the session string "
                         "(Telethon or Pyrogram) you want to add to the bot:",
                         buttons=[Button.inline("◀️ Cancel", b"m:home")])
    elif key == "s2t":
        tmp = db.dump_sessions_txt()
        accounts = db.get_accounts(uid)
        if not accounts:
            await event.answer("No accounts to export", alert=True)
            return
        await event.answer("Exporting…", alert=True)
        await bot.send_file(event.chat_id, tmp, caption=f"📄 Sessions TXT ({len(accounts)} accounts)")
        os.remove(tmp)
    elif key == "t2s":
        state[uid] = {"phase": "txt_import"}
        await event.edit("📄 <b>TXT→Session</b>\n\nSend the <b>.txt</b> file "
                         "(format: library|phone|name|session per line):",
                         buttons=[Button.inline("◀️ Cancel", b"m:home")])
    elif key == "s2td":
        await prompt_tdata_account(event, uid, "to_tdata")
    elif key == "td2s":
        state[uid] = {"phase": "tdata_import"}
        await event.edit("📁 <b>TData→Session</b>\n\nUpload the <b>tdata.zip</b> "
                         "folder (zip the tdata folder first):",
                         buttons=[Button.inline("◀️ Cancel", b"m:home")])
    elif key == "spam":
        await run_spam_checker(event, uid)
    elif key == "2fa":
        await prompt_2fa_account(event, uid)
    elif key == "alerts":
        await show_alert_settings(event, uid)
    elif key == "admin":
        await admin_panel(event, uid)
    elif key == "db":
        tmp = db.dump_to_file()
        await event.answer("Dumping…", alert=True)
        await bot.send_file(event.chat_id, tmp,
                            caption=f"🗄️ Database backup ({len(db.all_accounts())} accounts)")
        os.remove(tmp)


# ---------------------------------------------------------------------------
# My Accounts
# ---------------------------------------------------------------------------
async def show_my_accounts(event, uid):
    accounts = db.get_accounts(uid)
    if not accounts:
        await event.edit("👤 <b>My Accounts</b>\n\nYou have <b>0</b> stored accounts.",
                         buttons=[[Button.inline("➕ Add Account", b"m:add")],
                                  [Button.inline("◀️ Menu", b"m:home")]])
        return
    lines = [f"👤 <b>My Accounts</b> ({len(accounts)})\n"]
    rows = []
    for i, acc in enumerate(accounts, 1):
        lines.append(f"<b>{i}.</b> {acc.get('name','?')} · <code>{acc.get('phone','?')}</code>")
        rows.append([Button.inline(f"{i}. {acc.get('name','?')} · {acc.get('phone','?')}",
                                   f"a:sel:{acc['account_id']}".encode())])
    rows.append([Button.inline("◀️ Menu", b"m:home")])
    await event.edit("\n".join(lines), buttons=rows)


async def handle_account_cb(event, data, uid):
    parts = data.split(":")
    action = parts[0]
    aid = parts[1] if len(parts) > 1 else None
    acc = db.get_account_by_id(aid) if aid else None
    if action != "sel" and not acc:
        await event.answer("Account not found", alert=True)
        return
    if action != "sel" and not can_manage(acc, uid):
        await event.answer("⛔ Not your account", alert=True)
        return

    if action == "sel":
        await event.edit(acc_summary(acc), buttons=account_menu(acc))

    elif action == "view":
        sess = acc["session_string"]
        await event.edit(acc_summary(acc) +
                         f"\n\n🔑 <b>Full Session String</b>:\n<code>{sess}</code>",
                         buttons=[[Button.inline("◀️ Back", f"a:sel:{aid}".encode())]])

    elif action == "otp":
        await event.answer("Sending code…", alert=True)
        try:
            r = await ops.send_otp(fmt_phone(acc["phone"]))
            await event.edit(f"✅ <b>OTP sent</b> to <code>{acc['phone']}</code>\n"
                             f"Code via SMS/Telegram. Use it to log in on the new device.",
                             buttons=[[Button.inline("◀️ Back", f"a:sel:{aid}".encode())]])
        except Exception as e:
            await event.edit(f"❌ Could not send OTP:\n<code>{e}</code>",
                             buttons=[[Button.inline("◀️ Back", f"a:sel:{aid}".encode())]])

    elif action == "spam":
        await event.answer("Checking…", alert=True)
        r = await ops.check_account(acc["session_string"])
        if r.get("ok"):
            await event.edit(f"🕵️ <b>Spam / Status Check</b>\n\n"
                             f"Name: <b>{r['name']}</b>\nPhone: <code>{r['phone']}</code>\n"
                             f"ID: <code>{r['id']}</code>\nDC: <code>{r['dc']}</code>\n"
                             f"Flags: {' '.join(r['flags'])}\n\n"
                             f"✅ <b>Account is healthy / not spam-limited.</b>",
                             buttons=[[Button.inline("◀️ Back", f"a:sel:{aid}".encode())]])
        else:
            await event.edit(f"❌ <b>Problem</b>: {r.get('reason','unknown')}",
                             buttons=[[Button.inline("◀️ Back", f"a:sel:{aid}".encode())]])

    elif action == "2fa":
        # enable/disable/change flows are handled by handle_2fa_cb but store target
        target = parts[2]
        state[uid] = {"phase": "2fa", "account_id": aid, "2fa_action": target, "2fa_step": "curr"}
        if target == "enable":
            await event.edit("🔐 <b>Enable 2FA</b>\n\nIf the account already has 2FA, "
                             "send its current password. If none, send <code>none</code>:",
                             buttons=[Button.inline("◀️ Cancel", f"a:sel:{aid}".encode())])
        elif target == "disable":
            await event.edit("🔓 <b>Disable 2FA</b>\n\nSend the account's current 2FA password:",
                             buttons=[Button.inline("◀️ Cancel", f"a:sel:{aid}".encode())])
        else:  # change
            await event.edit("🔄 <b>Change 2FA</b>\n\nSend the account's current 2FA password "
                             "(or <code>none</code> if none):",
                             buttons=[Button.inline("◀️ Cancel", f"a:sel:{aid}".encode())])

    elif action == "kill":
        sessions = await ops.list_sessions(acc["session_string"])
        rows = []
        text = f"💥 <b>Kill Session</b> — {acc.get('name','?')}\n\n"
        for s in sessions:
            mark = "⭐ CURRENT" if s["current"] else ""
            text += f"• <code>{s['hash']}</code> {s['device']} ({s['platform']}) {mark}\n"
            if not s["current"]:
                rows.append([Button.inline(f"Kill {s['device']} ({s['hash']})",
                                           f"a:killone:{aid}:{s['hash']}".encode())])
        rows.append([Button.inline("💣 Kill ALL sessions (logout everywhere)", f"a:killall:{aid}".encode())])
        rows.append([Button.inline("◀️ Back", f"a:sel:{aid}".encode())])
        await event.edit(text, buttons=rows)

    elif action == "killone":
        h = int(parts[2])
        try:
            await ops.kill_session(acc["session_string"], h)
            await event.edit("✅ Session killed.",
                             buttons=[[Button.inline("◀️ Back", f"a:sel:{aid}".encode())]])
        except Exception as e:
            await event.edit(f"❌ {e}", buttons=[[Button.inline("◀️ Back", f"a:sel:{aid}".encode())]])

    elif action == "killall":
        try:
            await ops.kill_session(acc["session_string"])
            # session itself is now invalid; remove from bot
            db.delete_account(acc["session_string"])
            await event.edit("💣 All sessions killed (account fully logged out) & removed from bot.",
                             buttons=[[Button.inline("◀️ Menu", b"m:home")]])
        except Exception as e:
            await event.edit(f"❌ {e}", buttons=[[Button.inline("◀️ Back", f"a:sel:{aid}".encode())]])

    elif action == "term":
        await event.answer("Terminating others…", alert=True)
        try:
            killed = await ops.terminate_others(acc["session_string"])
            await event.edit(f"✅ <b>Terminated {killed}</b> other session(s).\n"
                             f"Current session kept.",
                             buttons=[[Button.inline("◀️ Back", f"a:sel:{aid}".encode())]])
        except Exception as e:
            await event.edit(f"❌ {e}", buttons=[[Button.inline("◀️ Back", f"a:sel:{aid}".encode())]])

    elif action == "delchat":
        await event.edit(f"🧹 <b>Delete all chats</b> for <b>{acc.get('name','?')}</b>?\n\n"
                         f"This will delete <b>every chat, group, channel and saved messages</b> "
                         f"of this account. Cannot be undone.",
                         buttons=[
                             [Button.inline("✅ Yes, delete ALL chats", f"a:delchaty:{aid}".encode())],
                             [Button.inline("◀️ Cancel", f"a:sel:{aid}".encode())],
                         ])

    elif action == "delchaty":
        await event.answer("Deleting all chats… (may take a while)", alert=True)
        try:
            r = await ops.delete_chats(acc["session_string"])
            await event.edit(f"✅ Deleted <b>{r['deleted']}</b> chats "
                             f"(errors: {r['errors']}).",
                             buttons=[[Button.inline("◀️ Back", f"a:sel:{aid}".encode())]])
        except Exception as e:
            await event.edit(f"❌ {e}", buttons=[[Button.inline("◀️ Back", f"a:sel:{aid}".encode())]])

    elif action == "tdata":
        await event.answer("Converting… (needs isolated env + internet)", alert=True)
        res = await run_tdata("to_tdata", acc["session_string"], f"tdata_{aid}")
        if res.get("ok"):
            zip_path = zip_tdata(res["out_dir"])
            await bot.send_file(event.chat_id, zip_path,
                                caption=f"📁 tdata for <b>{acc.get('name','?')}</b>")
            os.remove(zip_path)
            await event.edit(f"✅ tdata generated for <b>{acc.get('name','?')}</b>",
                             buttons=[[Button.inline("◀️ Back", f"a:sel:{aid}".encode())]])
        else:
            await event.edit(f"❌ tdata conversion failed:\n<code>{res.get('error','?')}</code>\n\n"
                             f"Ensure the isolated env exists (run setup_tdata_env.sh) and "
                             f"the server has internet.",
                             buttons=[[Button.inline("◀️ Back", f"a:sel:{aid}".encode())]])

    elif action == "remove":
        await event.edit(f"🗑 Remove <b>{acc.get('name','?')}</b> ({acc.get('phone','?')}) "
                         f"from the bot?\n\nThis deletes the stored session.",
                         buttons=[
                             [Button.inline("✅ Yes, remove", f"a:removey:{aid}".encode())],
                             [Button.inline("◀️ Cancel", f"a:sel:{aid}".encode())],
                         ])

    elif action == "removey":
        db.delete_account_by_id(aid)
        await event.answer("Removed ✅")
        await show_my_accounts(event, uid)


# ---------------------------------------------------------------------------
# 2FA state continuation
# ---------------------------------------------------------------------------
async def handle_2fa_cb(event, data, uid):
    # Only used if we need confirmation callbacks for 2FA; currently 2FA is text-driven
    await event.answer("Send your password as text.", alert=True)


# ---------------------------------------------------------------------------
# Text / file handler (login flow + various inputs)
# ---------------------------------------------------------------------------
@bot.on(events.NewMessage)
async def on_text(event):
    uid = event.sender_id
    if not authorized(uid):
        return
    mark_activity()
    text = (event.raw_text or "").strip()
    print(f"[LOG] text from {uid}: {text[:40]!r}")
    st = state.get(uid)

    # --- Add account: phone -> code -> 2fa ---
    if st and st.get("phase") == "phone":
        await start_login(event, uid, fmt_phone(text))
        return
    if st and st.get("phase") == "code":
        await finish_login_code(event, uid, text)
        return
    if st and st.get("phase") == "2fa_login":
        await finish_login_2fa(event, uid, text)
        return

    # --- Get OTP ---
    if st and st.get("phase") == "otp":
        state.pop(uid, None)
        try:
            r = await ops.send_otp(fmt_phone(text))
            await event.reply(f"✅ <b>OTP sent</b> to <code>{r['phone']}</code>.\n"
                              f"Next code can be requested in {r.get('next_code_timeout','?')}s.",
                              buttons=[[Button.inline("◀️ Menu", b"m:home")]])
        except Exception as e:
            await event.reply(f"❌ {e}", buttons=[[Button.inline("◀️ Menu", b"m:home")]])
        return

    # --- Import session string ---
    if st and st.get("phase") == "import":
        state.pop(uid, None)
        await import_session(event, uid, text)
        return

    # --- 2FA flows ---
    if st and st.get("phase") == "2fa":
        await process_2fa_text(event, uid, st, text)
        return

    # --- Admin add user ---
    if st and st.get("phase") == "admin_add":
        if text.isdigit():
            db.add_db_admin(int(text)); db.refresh_admin_cache()
            await event.reply(f"✅ Admin added: <code>{text}</code>",
                              buttons=[[Button.inline("◀️ Admin", b"m:admin")]])
        else:
            await event.reply("❌ Please send a numeric user ID.")
        state.pop(uid, None)
        return
    if st and st.get("phase") == "admin_rm":
        if text.isdigit():
            db.remove_db_admin(int(text)); db.refresh_admin_cache()
            await event.reply(f"➖ Admin removed: <code>{text}</code>",
                              buttons=[[Button.inline("◀️ Admin", b"m:admin")]])
        else:
            await event.reply("❌ Please send a numeric user ID.")
        state.pop(uid, None)
        return

    # --- File uploads ---
    if event.file:
        await handle_file_upload(event, uid)


# ---------------------------------------------------------------------------
# Login flow (Telethon)
# ---------------------------------------------------------------------------
async def start_login(event, uid, phone):
    state[uid].update({"phase": "code", "phone": phone})
    client = TelegramClient(StringSession(), config.API_ID, config.API_HASH, connection_retries=None)
    await client.connect()
    try:
        sent = await client.send_code_request(phone)
        state[uid]["code_hash"] = sent.phone_code_hash
        _login_clients[uid] = client
        await event.reply(f"💬 Login code sent to <code>{phone}</code>.\nSend it here:",
                          buttons=[Button.inline("◀️ Cancel", b"m:home")])
    except Exception as e:
        await event.reply(f"❌ {e}")
        state.pop(uid, None)
        try:
            await client.disconnect()
        except Exception:
            pass


async def finish_login_code(event, uid, code):
    st = state.get(uid)
    if not st or st.get("phase") != "code":
        return
    client = _login_clients.get(uid)
    code = code.strip().replace(" ", "")
    try:
        await client.sign_in(st["phone"], code, phone_code_hash=st.get("code_hash"))
    except SessionPasswordNeededError:
        st["phase"] = "2fa_login"
        await event.reply("🔐 This account has 2FA. Send your <b>password</b>:")
        return
    except (PhoneCodeInvalidError, PhoneCodeExpiredError):
        await event.reply("❌ Invalid/expired code. Use <b>Add Account</b> to restart.",
                          buttons=[[Button.inline("◀️ Menu", b"m:home")]])
        state.pop(uid, None)
        _login_clients.pop(uid, None)
        return
    except Exception as e:
        await event.reply(f"❌ {e}")
        state.pop(uid, None)
        _login_clients.pop(uid, None)
        return
    me = await client.get_me()
    sess = client.session.save()
    await client.disconnect()
    _login_clients.pop(uid, None)
    await save_session(event, uid, st["phone"], sess, me)
    state.pop(uid, None)


async def finish_login_2fa(event, uid, pw):
    st = state.get(uid)
    if not st or st.get("phase") != "2fa_login":
        return
    client = _login_clients.get(uid)
    try:
        await client.sign_in(password=pw)
    except Exception as e:
        await event.reply(f"❌ Wrong password or error: {e}")
        return
    me = await client.get_me()
    sess = client.session.save()
    await client.disconnect()
    _login_clients.pop(uid, None)
    await save_session(event, uid, st["phone"], sess, me)
    state.pop(uid, None)


async def save_session(event, uid, phone, sess, me):
    name = (me.first_name or "") + (" " + me.last_name if me.last_name else "")
    acc = {
        "user_id": int(uid),
        "library": "telethon",
        "phone": phone,
        "name": name.strip() or "Unknown",
        "session_string": sess,
        "telegram_id": getattr(me, "id", "?"),
        "added_at": time.time(),
        "alert_enabled": False,
    }
    db.add_account(acc)
    await event.reply(
        f"✅ <b>Account added!</b>\n\n"
        f"Name: <b>{name.strip()}</b>\nTelegram ID: <code>{me.id}</code>\n"
        f"Phone: <code>{phone}</code>\n\n"
        f"Session: <code>{mask_session(sess)}</code>",
        buttons=[[Button.inline("👤 My Accounts", b"m:list")],
                 [Button.inline("🏠 Menu", b"m:home")]],
    )


# ---------------------------------------------------------------------------
# Import session string (Telethon or Pyrogram)
# ---------------------------------------------------------------------------
async def import_session(event, uid, sess):
    sess = sess.strip()
    try:
        import converters
        fmt = converters.detect_format(sess)
        if fmt == "pyrogram":
            sess = converters.pyro_to_tele(sess)
        elif fmt == "unknown":
            # try telethon parse
            try:
                StringSession(sess)
            except Exception:
                raise ValueError("Invalid session string format")
        client = TelegramClient(StringSession(sess), config.API_ID, config.API_HASH,
                                connection_retries=None)
        await client.connect()
        if not await client.is_user_authorized():
            await client.disconnect()
            raise ValueError("Session is not authorized")
        me = await client.get_me()
        await client.disconnect()
        name = (me.first_name or "") + (" " + me.last_name if me.last_name else "")
        acc = {
            "user_id": int(uid),
            "library": "telethon",
            "phone": fmt_phone(me.phone),
            "name": name.strip() or "Unknown",
            "session_string": sess,
            "telegram_id": me.id,
            "added_at": time.time(),
            "alert_enabled": False,
        }
        db.add_account(acc)
        await event.reply(f"✅ <b>Session imported!</b>\nName: <b>{acc['name']}</b>\n"
                          f"Phone: <code>{acc['phone']}</code>",
                          buttons=[[Button.inline("👤 My Accounts", b"m:list")]])
    except Exception as e:
        await event.reply(f"❌ Import failed:\n<code>{e}</code>",
                          buttons=[[Button.inline("◀️ Menu", b"m:home")]])


# ---------------------------------------------------------------------------
# 2FA processing
# ---------------------------------------------------------------------------
async def process_2fa_text(event, uid, st, text):
    aid = st["account_id"]
    acc = db.get_account_by_id(aid)
    if not acc:
        state.pop(uid, None)
        await event.reply("❌ Account not found.")
        return
    action = st["2fa_action"]
    curr = text if text.lower() != "none" else None

    if st.get("2fa_step") == "curr":
        st["2fa_step"] = "new"
        st["curr_pw"] = curr
        if action == "disable":
            # disable: no new password needed
            await event.answer("Disabling 2FA…", alert=True)
            try:
                await ops.set_2fa(acc["session_string"], curr, None)
                await event.reply("🔓 <b>2FA disabled.</b>",
                                  buttons=[[Button.inline("◀️ Back", f"a:sel:{aid}".encode())]])
            except Exception as e:
                await event.reply(f"❌ {e}",
                                  buttons=[[Button.inline("◀️ Back", f"a:sel:{aid}".encode())]])
            state.pop(uid, None)
            return
        await event.reply("Now send the <b>new password</b> (for enable/change):")
        return

    if st.get("2fa_step") == "new":
        new_pw = text.strip() if text.lower() != "none" else None
        if not new_pw and action in ("enable", "change"):
            await event.reply("❌ New password can't be empty. Send it again:")
            return
        try:
            await ops.set_2fa(acc["session_string"], st.get("curr_pw"), new_pw)
            await event.reply("✅ <b>2FA updated.</b>",
                              buttons=[[Button.inline("◀️ Back", f"a:sel:{aid}".encode())]])
        except Exception as e:
            await event.reply(f"❌ {e}",
                              buttons=[[Button.inline("◀️ Back", f"a:sel:{aid}".encode())]])
        state.pop(uid, None)


# ---------------------------------------------------------------------------
# Spam checker (bulk)
# ---------------------------------------------------------------------------
async def run_spam_checker(event, uid):
    accounts = db.get_accounts(uid)
    if not accounts:
        await event.answer("No accounts", alert=True)
        return
    await event.answer("Checking all accounts…", alert=True)
    lines = ["🕵️ <b>Spam / Status Check</b>\n"]
    for acc in accounts:
        r = await ops.check_account(acc["session_string"])
        if r.get("ok"):
            lines.append(f"✅ <b>{r['name']}</b> · <code>{r['phone']}</code> — OK "
                         f"{' '.join(r['flags'])}")
        else:
            lines.append(f"❌ <b>{acc.get('name','?')}</b> · <code>{acc.get('phone','?')}</code> "
                         f"— {r.get('reason','dead')}")
    await event.edit("\n".join(lines),
                     buttons=[[Button.inline("◀️ Menu", b"m:home")]])


# ---------------------------------------------------------------------------
# Alert settings
# ---------------------------------------------------------------------------
async def show_alert_settings(event, uid):
    s = db.get_settings(uid)
    enabled = s.get("alert_enabled", False)
    await event.edit(
        f"⚙️ <b>Alert Settings</b>\n\n"
        f"Current: <b>{'🔴 ON' if enabled else '⚪ OFF'}</b>\n\n"
        "When ON, the bot periodically checks your stored accounts and alerts "
        "you if a session gets terminated / logged out.",
        buttons=[
            [Button.inline("🔴 Enable Alerts", b"al:on"),
             Button.inline("⚪ Disable Alerts", b"al:off")],
            [Button.inline("◀️ Menu", b"m:home")],
        ],
    )


async def handle_alert_cb(event, data, uid):
    if not authorized(uid):
        return
    val = True if data == "al:on" else False
    db.set_setting(uid, "alert_enabled", val)
    # also enable alerts on all owned accounts
    for acc in db.get_accounts(uid):
        db.update_account(acc["account_id"], {"alert_enabled": val})
    await event.answer(f"Alerts {'enabled' if val else 'disabled'} ✅")
    await show_alert_settings(event, uid)


# ---------------------------------------------------------------------------
# Admin / users
# ---------------------------------------------------------------------------
async def admin_panel(event, uid):
    if not config.is_owner(uid):
        await event.answer("⛔ Owner only", alert=True)
        return
    admins = db.get_db_admins()
    lines = ["👑 <b>Admin / Users Panel</b>\n\nAdmins added via bot:\n"]
    lines += [f"• <code>{a}</code>" for a in admins] or ["• (none)"]
    lines.append(f"\nOwner: <code>{config.OWNER_ID}</code>")
    await event.edit("\n".join(lines), buttons=[
        [Button.inline("➕ Add User", b"adm:add")],
        [Button.inline("➖ Remove User", b"adm:rm")],
        [Button.inline("◀️ Menu", b"m:home")],
    ])


async def handle_admin_cb(event, data, uid):
    if not config.is_owner(uid):
        await event.answer("⛔ Owner only", alert=True)
        return
    act = data.split(":")[1]
    if act == "add":
        state[uid] = {"phase": "admin_add"}
        await event.edit("Send the <b>Telegram user ID</b> to add as admin:",
                         buttons=[Button.inline("◀️ Cancel", b"m:admin")])
    elif act == "rm":
        state[uid] = {"phase": "admin_rm"}
        await event.edit("Send the <b>user ID</b> to remove from admins:",
                         buttons=[Button.inline("◀️ Cancel", b"m:admin")])


# ---------------------------------------------------------------------------
# TData integration
# ---------------------------------------------------------------------------
def run_tdata(mode, arg1, arg2):
    """Run the converter in the isolated env. Returns dict result."""
    if not os.path.exists(config.TDATA_PYTHON):
        return {"ok": False,
                "error": "TData converter environment is not installed. "
                         "Run ./setup_tdata_env.sh (needs Python 3.8-3.11) first."}
    env = dict(os.environ)
    env["API_ID"] = str(config.API_ID)
    env["API_HASH"] = config.API_HASH
    env["PYTHONPATH"] = config.TDATA_SHIM + os.pathsep + env.get("PYTHONPATH", "")
    try:
        r = subprocess.run(
            [config.TDATA_PYTHON, config.TDATA_SCRIPT, mode, arg1, arg2],
            capture_output=True, text=True, timeout=180, env=env,
        )
        out = (r.stdout or "").strip()
        # last line is json
        last = out.splitlines()[-1] if out.splitlines() else "{}"
        import json
        return json.loads(last)
    except Exception as e:
        return {"ok": False, "error": str(e)}


def zip_tdata(folder):
    zf = tempfile.mktemp(suffix=".zip")
    with zipfile.ZipFile(zf, "w", zipfile.ZIP_DEFLATED) as z:
        for root, dirs, files in os.walk(folder):
            for f in files:
                full = os.path.join(root, f)
                z.write(full, os.path.relpath(full, folder))
    return zf


async def prompt_tdata_account(event, uid, mode):
    accounts = db.get_accounts(uid)
    if not accounts:
        await event.answer("No accounts", alert=True)
        return
    rows = []
    for acc in accounts:
        rows.append([Button.inline(f"{acc.get('name','?')} · {acc.get('phone','?')}",
                                   f"a:tdata:{acc['account_id']}".encode())])
    rows.append([Button.inline("◀️ Menu", b"m:home")])
    await event.edit("📁 <b>Session→TData</b>\n\nChoose an account to convert to "
                     "Telegram Desktop tdata:", buttons=rows)


# ---------------------------------------------------------------------------
# File uploads (txt import / tdata import)
# ---------------------------------------------------------------------------
async def handle_file_upload(event, uid):
    st = state.get(uid)
    if not st:
        return
    if st.get("phase") == "txt_import":
        path = await event.download_media(file=tempfile.mktemp(suffix=".txt"))
        try:
            await import_from_txt(event, uid, path)
        finally:
            os.remove(path)
        state.pop(uid, None)
    elif st.get("phase") == "tdata_import":
        path = await event.download_media(file=tempfile.mktemp(suffix=".zip"))
        try:
            await import_from_tdata_zip(event, uid, path)
        finally:
            os.remove(path)
        state.pop(uid, None)


async def import_from_txt(event, uid, path):
    count = 0
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or "|" not in line:
                continue
            parts = line.split("|")
            if len(parts) < 4:
                continue
            lib, phone, name, sess = parts[0], parts[1], parts[2], parts[3]
            try:
                if lib == "pyrogram":
                    import converters
                    sess = converters.pyro_to_tele(sess)
                # validate
                StringSession(sess)
            except Exception:
                continue
            db.add_account({
                "user_id": int(uid), "library": "telethon", "phone": phone,
                "name": name, "session_string": sess,
                "telegram_id": "imported", "added_at": time.time(),
                "alert_enabled": False,
            })
            count += 1
    await event.reply(f"✅ Imported <b>{count}</b> sessions from txt.",
                      buttons=[[Button.inline("👤 My Accounts", b"m:list")]])


async def import_from_tdata_zip(event, uid, zip_path):
    folder = tempfile.mkdtemp(suffix="_tdata_in")
    try:
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(folder)
        out_file = tempfile.mktemp(suffix=".sess")
        res = run_tdata("to_session", folder, out_file)
        if not res.get("ok"):
            await event.reply(f"❌ tdata→session failed:\n<code>{res.get('error','?')}</code>\n\n"
                              f"Ensure the isolated env exists (setup_tdata_env.sh).",
                              buttons=[[Button.inline("◀️ Menu", b"m:home")]])
            return
        with open(out_file, "r", encoding="utf-8") as f:
            sess = f.read().strip()
        # add account (best-effort fetch of details; add even if get_me fails)
        name, phone, tid = "Unknown", "?", "?"
        try:
            client = TelegramClient(StringSession(sess), config.API_ID, config.API_HASH,
                                    connection_retries=None)
            await client.connect()
            me = await client.get_me()
            name = ((me.first_name or "") + (" " + me.last_name if me.last_name else "")).strip() or "Unknown"
            phone = fmt_phone(me.phone)
            tid = me.id
            await client.disconnect()
        except Exception:
            tid = res.get("user_id", "?")
        db.add_account({
            "user_id": int(uid), "library": "telethon",
            "phone": phone, "name": name,
            "session_string": sess, "telegram_id": tid,
            "added_at": time.time(), "alert_enabled": False,
        })
        await event.reply(f"✅ <b>tdata imported!</b>\nName: <b>{name}</b>\n"
                          f"Telegram ID: <code>{tid}</code>",
                          buttons=[[Button.inline("👤 My Accounts", b"m:list")]])
    except Exception as e:
        await event.reply(f"❌ {e}", buttons=[[Button.inline("◀️ Menu", b"m:home")]])


# ---------------------------------------------------------------------------
# Idle / sleep-mode watchdog
# ---------------------------------------------------------------------------
async def idle_sleeper():
    """After IDLE_SLEEP_MINUTES of no activity, disconnect from Telegram to
    save resources (sleep mode). Auto-wakes on the next message/activity."""
    global _idle_sleeping
    minutes = config.IDLE_SLEEP_MINUTES
    if minutes <= 0:
        print("[idle] idle-sleep disabled (IDLE_SLEEP_MINUTES=0)")
        return
    interval = max(5, config.IDLE_CHECK_SECONDS)
    print(f"[idle] idle-sleep enabled: sleep after {minutes} min of no activity")
    while True:
        await asyncio.sleep(interval)
        try:
            idle_for = time.time() - _last_activity
            if idle_for >= minutes * 60 and bot.is_connected():
                _idle_sleeping = True
                print(f"[idle] no activity for {int(idle_for//60)} min -> SLEEP MODE "
                      f"(disconnecting to save resources)")
                try:
                    await bot.disconnect()
                except Exception:
                    pass
        except Exception as e:
            print(f"[idle] error: {e}")


# ---------------------------------------------------------------------------
# Background session monitor (alerts)
# ---------------------------------------------------------------------------
async def monitor_loop():
    while True:
        try:
            for acc in db.all_accounts():
                if not acc.get("alert_enabled"):
                    continue
                # only check accounts owned by users who enabled alerts
                owner = acc.get("user_id")
                if not db.get_settings(owner).get("alert_enabled"):
                    continue
                try:
                    r = await ops.check_account(acc["session_string"])
                    if not r.get("ok"):
                        await bot.send_message(
                            owner,
                            f"⚠️ <b>Alert</b>\n\nYour account <b>{acc.get('name','?')}</b> "
                            f"({acc.get('phone','?')}) session appears to have been "
                            f"<b>terminated / logged out</b>.\n\n"
                            f"Reason: {r.get('reason','unknown')}",
                        )
                        db.update_account(acc["account_id"], {"alert_enabled": False})
                except Exception:
                    pass
        except Exception as e:
            print("[monitor]", e)
        await asyncio.sleep(3600)


# ---------------------------------------------------------------------------
# Health server (for Railway/Render to keep the service alive)
# ---------------------------------------------------------------------------
async def health_server():
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            body = b"ok"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *a):
            pass

    port = int(os.getenv("PORT", "8000"))
    server = HTTPServer(("0.0.0.0", port), H)
    print(f"[health] listening on :{port}")
    await asyncio.get_running_loop().run_in_executor(None, server.serve_forever)


# ---------------------------------------------------------------------------
# Keep-alive for Render free tier (prevents the service sleeping)
# ---------------------------------------------------------------------------
async def keepalive():
    """Ping the Render service URL (and extra URLs) periodically so the free
    tier does NOT sleep after 15 minutes of no traffic. Works even if the bot
    is idle — Telegram bots get no inbound HTTP, so this self-ping keeps the
    container alive."""
    import urllib.request

    urls = []
    if config.KEEPALIVE_URL:
        urls.append(config.KEEPALIVE_URL)
    if config.KEEPALIVE_EXTRA:
        urls += [u.strip() for u in config.KEEPALIVE_EXTRA.split(",") if u.strip()]
    if not urls:
        print("[keepalive] disabled (set KEEPALIVE_URL on Render to enable)")
        return
    interval = max(60, config.KEEPALIVE_INTERVAL)
    print(f"[keepalive] enabled: {len(urls)} URL(s), every {interval}s")
    while True:
        await asyncio.sleep(interval)
        for u in urls:
            try:
                await asyncio.get_running_loop().run_in_executor(
                    None,
                    lambda u=u: urllib.request.urlopen(u, timeout=10).read(),
                )
                print(f"[keepalive] pinged {u}")
            except Exception as e:
                print(f"[keepalive] ping failed {u}: {e}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
async def _start_retry():
    """Keep trying to connect to Telegram in the background so health stays up."""
    while True:
        try:
            await asyncio.wait_for(bot.start(bot_token=config.BOT_TOKEN), timeout=120)
            print(f"Bot connected: @{(await bot.get_me()).username}")
            return
        except Exception as e:
            print(f"[bot] connect retry failed ({e}); retrying in 10s…")
            await asyncio.sleep(10)


async def run_bot():
    """Run the bot with automatic reconnection on network drops."""
    while True:
        try:
            await bot.run_until_disconnected()
        except Exception as e:
            print(f"[bot] disconnected ({e}); reconnecting in 3s…")
            await asyncio.sleep(3)


async def main():
    db.refresh_admin_cache()
    if config.MISSING:
        print("Missing env:", ", ".join(config.MISSING))
        return
    print(f"Starting {config.BOT_NAME}… DB={'MongoDB' if db.uses_mongo() else 'JSON'}")
    # Health server FIRST (so Render health check always responds, even if the
    # Telegram MTProto connection is slow/hanging).
    asyncio.get_running_loop().create_task(health_server())
    asyncio.get_running_loop().create_task(keepalive())
    # Connect to Telegram (may retry/be slow; health stays up meanwhile).
    try:
        await asyncio.wait_for(bot.start(bot_token=config.BOT_TOKEN), timeout=120)
    except Exception as e:
        print(f"[bot] start failed ({e}); retrying in background…")
        asyncio.get_running_loop().create_task(_start_retry())
    try:
        me = await bot.get_me()
        print(f"Bot running as @{me.username}")
    except Exception:
        me = None
    asyncio.get_running_loop().create_task(monitor_loop())
    asyncio.get_running_loop().create_task(idle_sleeper())
    await run_bot()


if __name__ == "__main__":
    asyncio.run(main())
