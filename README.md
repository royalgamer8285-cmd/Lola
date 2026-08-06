# 🔐 Premium Session Bot

A premium Telegram bot that manages Telegram accounts through their **session
strings** — add/log-in, store, view, get OTP, convert, back up, control 2FA and
sessions, delete chats, spam-check, and convert to/from **Telegram Desktop
tdata**.

---

## ✅ All features

| Feature | What it does |
|---------|--------------|
| **➕ Add Account** | Log in with phone number + OTP (+ 2FA) and save the session. |
| **👤 My Accounts** | List every stored account (name, phone, Telegram ID). Tap one for all actions. |
| **🔑 Get OTP** | Send a fresh login code to an account's phone. |
| **📥 Import Session** | Paste a session string (Telethon / Pyrogram) to add it. |
| **📄 Session→TXT** | Export all sessions to a `.txt` backup. |
| **📄 TXT→Session** | Import accounts from a `.txt` file. |
| **📁 Session→TData** | Generate a Telegram Desktop `tdata` folder from an active session. |
| **📁 TData→Session** | Import a session from an uploaded `tdata.zip`. |
| **🕵️ Spam Checker** | Check account health / restrictions (bulk + per account). |
| **🔐 Enable / Disable / Change 2FA** | Full 2-step-verification control per account. |
| **💥 Kill Session** | Kill one session or ALL sessions (logout everywhere). |
| **🔁 Terminate Others** | Terminate every other session, keep the current one. |
| **🧹 Delete Chats** | Delete every chat/group/channel of an account. |
| **🗑 Remove Account** | Remove an account from the bot. |
| **⚙️ Alert Settings** | Periodic check; be alerted if a session gets terminated/logged out. |
| **👑 Admin / Users** | Owner adds/removes admins by user ID; list added users. |
| **🗄️ DB Backup** | Download the whole database as a file. |
| **ℹ️ Help** | List all commands/features. |

---

## 📦 Setup

### 1. Dependencies & environment

```bash
cd sessionbot
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# edit .env -> API_ID, API_HASH, BOT_TOKEN, OWNER_ID, MONGO_URI
```

### 2. TData environment (optional, only for Session↔TData)

TData conversion uses `opentele`, which requires **Python 3.9–3.11** and
**Telethon 1.24** (isolated from the main bot). Build it once:

```bash
./setup_tdata_env.sh        # needs python3.9/3.10/3.11 installed
```

If you don't need TData features, skip this — everything else works without it.

### 3. Run

```bash
./run.sh                    # or: python main.py
```

Open your bot in Telegram and press **/start**.

---

## 🔑 Credentials (in `.env`)

- `API_ID`, `API_HASH` — from https://my.telegram.org/apps
- `BOT_TOKEN` — from @BotFather
- `OWNER_ID` — your numeric Telegram user ID
- `MONGO_URI` — MongoDB connection string (empty => local JSON fallback)

> ⚠️ **Security:** The `.env` file contains full control of your bot + DB.
> Keep it private and **rotate the credentials** if they were ever shared
> publicly (they were pasted in a chat to build this).

---

## ⚠️ Important notes

- **Session = full account access.** Treat like a password. Only give access to
  trusted admins.
- **TData→Session / Session→TData** needs the server to have internet and the
  isolated env built. Session→TData also requires the account to be **online**
  (to read its user info).
- **Delete Chats** is destructive and irreversible — it deletes all dialogs of
  the chosen account.
- **Kill ALL sessions** logs the account out everywhere and removes it from the
  bot.
- **Get OTP** sends a code to the account's **phone** (the bot can't read the
  SMS) so you can log the account in on a new device.
- If `MONGO_URI` is unreachable, the bot automatically uses a local JSON store
  (`data/store.json`) so it still runs.
- **Idle / sleep mode:** after `IDLE_SLEEP_MINUTES` (default 10) of no user
  activity, the bot disconnects to save resources and auto-wakes on the next
  message. Set to `0` to disable.
- **Credentials:** the bot reads `API_ID`, `API_HASH`, `BOT_TOKEN`, `OWNER_ID`
  and `MONGO_URI` from the `.env` file via `python-dotenv`. On Render/Docker the
  `.env` is copied into the image, so **you don't need to set separate env vars**
  (only `PORT`, which Render sets automatically).

---

## 📁 Files

```
sessionbot/
├── main.py               # bot: menus, login, all features
├── account_ops.py        # 2FA, kill/terminate, delete chats, spam check
├── converters.py         # session-string conversions
├── tdata_converter.py    # TData <-> session (runs in isolated env)
├── database.py           # MongoDB + JSON fallback storage
├── config.py             # env loader
├── setup_tdata_env.sh    # builds the isolated TData venv
├── run.sh                # run the bot
├── requirements.txt
├── .env.example
└── README.md
```
