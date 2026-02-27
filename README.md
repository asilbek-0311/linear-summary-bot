# Linear Daily Standup Telegram Bot

Sends a formatted Linear issue report to Telegram every **weekday at 08:00 CET**.

The report includes:
- ⏰ Overdue issues
- 🚨 Urgent / High priority issues (with owner)
- ✅ Issues completed in the last 24 h
- 🔄 Issues currently in progress (with owner)
- 📋 Todo / Up Next items

---

## Prerequisites

- Python 3.9 or newer
- A Telegram bot token (from [@BotFather](https://t.me/BotFather))
- A Linear personal API key

---

## Setup

### 1 — Get your Telegram bot token

1. Open Telegram and search for **@BotFather**
2. Send `/newbot` and follow the prompts
3. Copy the token (looks like `7123456789:AAF…`)

### 2 — Get your Linear API key

1. Go to **https://linear.app/settings/api**
2. Click **Create key**, give it a name (e.g. "Standup Bot")
3. Copy the key (looks like `lin_api_…`)

### 3 — Install dependencies

```bash
pip install -r requirements.txt
```

### 4 — Configure environment variables

```bash
cp .env.example .env
```

Edit `.env` and fill in:

```
TELEGRAM_TOKEN=7123456789:AAF...
LINEAR_API_KEY=lin_api_...
TELEGRAM_CHAT_ID=          # leave blank for now
```

### 5 — First run

```bash
python bot.py
```

### 6 — Get your Chat ID

Open Telegram and send `/start` to your bot.
It will reply with your chat ID, e.g.:

```
Your chat ID is: 123456789
```

### 7 — Update .env and restart

Add the chat ID to `.env`:

```
TELEGRAM_CHAT_ID=123456789
```

Restart the bot:

```bash
python bot.py
```

The bot will now send a report every **Monday–Friday at 08:00 CET**.

---

## Usage

| Command   | What it does                          |
|-----------|---------------------------------------|
| `/start`  | Shows your chat ID and welcome message |
| `/report` | Sends an instant report right now     |

---

## Running in the background

### Option A — screen (Linux/macOS)

```bash
screen -S standup-bot
python bot.py
# Detach with Ctrl+A then D
```

### Option B — nohup (Linux/macOS)

```bash
nohup python bot.py > bot.log 2>&1 &
```

### Option C — systemd service (Linux server)

Create `/etc/systemd/system/standup-bot.service`:

```ini
[Unit]
Description=Linear Standup Telegram Bot
After=network.target

[Service]
WorkingDirectory=/path/to/linear-telegram-bot
ExecStart=/usr/bin/python3 /path/to/linear-telegram-bot/bot.py
Restart=always
EnvironmentFile=/path/to/linear-telegram-bot/.env

[Install]
WantedBy=multi-user.target
```

Then enable it:

```bash
sudo systemctl enable --now standup-bot
```

### Option D — Free cloud hosting

- **[Railway](https://railway.app)** — upload the folder, set env vars in the dashboard, deploy
- **[Fly.io](https://fly.io)** — `fly launch` then `fly secrets set TELEGRAM_TOKEN=… LINEAR_API_KEY=…`

---

## Customisation

| What                        | Where in `bot.py`                   |
|-----------------------------|-------------------------------------|
| Send time (default 08:00)   | `time(hour=8, minute=0, …)` in `main()` |
| Timezone (default CET)      | `TIMEZONE = ZoneInfo("Europe/Berlin")` |
| Linear team                 | `LINEAR_TEAM_ID = "…"`              |
| Max issues per section      | The `[:10]` / `[:15]` slice limits  |
