# 🚀 Deploy the Premium Session Bot (24/7)

This bot needs a **permanent server** to run 24/7. A temporary sandbox will not
work because it goes to sleep between sessions. Use **Render** (web service),
**Railway**, or a **VPS**.

Everything you need is already in this folder:
- `Dockerfile` — builds the bot **and** the TData converter in one image
- `render.yaml` — Render blueprint (web service)
- `render_entry.sh` — Render container start script
- `railway.toml` — Railway config
- `docker_entry.sh` — Docker start script
- `.dockerignore` / `.gitignore`

---

## ⭐ Recommended: Render (web service, free tier, always-on)

### 1. Extract the zip, then push to GitHub
The zip contains a `sessionbot/` folder. **Do NOT upload the zip as-is.**
Open the `sessionbot/` folder and put its contents **at the root of your repo**
(so `main.py`, `Dockerfile`, `.env` etc. are all in the top level).

```bash
cd your-repo-folder
git add .
git commit -m "deploy"
git branch -M main
git remote add origin https://github.com/YOUR_USER/session-bot.git
git push -u origin main
```

> The `.env` file (with credentials) is **included** and committed — so you do
> NOT need to set separate env vars. `.gitignore` intentionally does not ignore
> `.env` for this deploy setup.

### 2. Deploy as a Web Service
1. [render.com](https://render.com) → **New +** → **Web Service**.
2. Connect your GitHub repo.
3. **Runtime: Docker** (Render auto-detects the `Dockerfile`).
   - **Root Directory:** leave **empty** (Dockerfile is at repo root).
   - **Build Command:** leave **empty** (Dockerfile handles install/build).
   - **Start Command:** leave **empty** (Dockerfile `CMD` runs the bot).
4. **No env vars needed** — credentials come from `.env`. Render sets `PORT`
   automatically.
5. Deploy. Watch **Logs** for:
   ```
   Starting Premium Session Bot… DB=MongoDB
   [health] listening on :8000
   [keepalive] enabled: 1 URL(s), every 300s
   Bot running as @sassyhottybot
   ```

### Important Render settings
- **Plan:** Free. Keep-alive keeps it awake.
- **Health check path:** `/` (health server returns `ok`).
- **Instance:** 1 (free).

> If Render does NOT auto-detect Docker and instead asks for commands, use:
> - Build Command: `pip install -r requirements.txt`
> - Start Command: `python -u main.py`

> **Update KEEPALIVE_URL:** after deploy, Render gives you a URL like
> `https://session-bot.onrender.com`. Edit that URL in `.env`, recommit & redeploy
> so the keep-alive pings the correct address (otherwise the free tier may sleep
> after 15 min).

---

## Option B — Railway (also easy)

1. Push to GitHub (same steps).
2. [railway.app](https://railway.app) → New Project → Deploy from GitHub.
3. Auto-detects Dockerfile. Set the same env vars + `PORT=8000`.
4. Railway keeps services running; optionally add `KEEPALIVE_URL` for safety.

---

## Option C — VPS (most reliable)

Any Ubuntu VPS:
```bash
cd /opt
git clone https://github.com/YOUR_USER/session-bot.git && cd session-bot
sudo apt update && sudo apt install -y python3 python3-venv python3-pip git
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
cp .env.example .env && nano .env   # paste credentials
./setup_tdata_env.sh                # for TData features
nohup ./venv/bin/python -u main.py > bot.log 2>&1 &
```
For auto-restart on reboot, use systemd (see below) or just a simple service.

---

## ⚠️ Important notes

- **Never** commit the real `.env` file to GitHub (it's in `.dockerignore` /
  `.gitignore`). Use the platform's env-var UI instead.
- The `Dockerfile` builds the TData converter automatically — no manual step.
- **Security:** these credentials were shared in a chat. Strongly consider
  rotating `BOT_TOKEN` (@BotFather `/revoke`) and the MongoDB password after you
  finish deploying, then update the env vars and restart.
