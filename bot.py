#!/usr/bin/env python3
"""
Linear Daily Standup Bot for Telegram
──────────────────────────────────────
Fetches issues from the Solarware v3 Linear team and sends a formatted
standup report to a Telegram chat every weekday at 08:00 CET.

Commands:
  /start   — greet and show your chat ID
  /report  — send an instant report now
"""

import html
import logging
import os
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv
from telegram import Bot, Update
from telegram.ext import Application, CommandHandler, ContextTypes

load_dotenv()

# ── Configuration ──────────────────────────────────────────────────────────────

TELEGRAM_TOKEN  = os.environ["TELEGRAM_TOKEN"]
LINEAR_API_KEY  = os.environ["LINEAR_API_KEY"]
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")  # set after first /start

LINEAR_TEAM_ID = "b26d26f0-cd45-45cd-9e8d-e5b2566c34af"  # Solarware v3
TIMEZONE = ZoneInfo("Europe/Berlin")

# ── Logging ────────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)s  %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)

# ── Linear GraphQL query ───────────────────────────────────────────────────────

LINEAR_GQL = """
query TeamIssues($teamId: String!) {
  team(id: $teamId) {
    name
    issues(
      first: 250
      filter: { state: { type: { nin: ["cancelled", "triage"] } } }
      orderBy: priority
    ) {
      nodes {
        identifier
        title
        state { name type }
        assignee { name }
        priority
        updatedAt
        dueDate
      }
    }
  }
}
"""


async def fetch_issues() -> dict | None:
    """Call the Linear GraphQL API and return team data, or None on failure."""
    async with httpx.AsyncClient(timeout=30) as client:
        try:
            r = await client.post(
                "https://api.linear.app/graphql",
                headers={
                    "Authorization": LINEAR_API_KEY,
                    "Content-Type": "application/json",
                },
                json={"query": LINEAR_GQL, "variables": {"teamId": LINEAR_TEAM_ID}},
            )
            data = r.json()
            if "errors" in data:
                logger.error("Linear API errors: %s", data["errors"])
                return None
            return data["data"]["team"]
        except Exception as exc:
            logger.exception("fetch_issues failed: %s", exc)
            return None


# ── Report builder ─────────────────────────────────────────────────────────────

PRIORITY_ICON = {1: "🚨", 2: "🔴", 3: "🟡", 4: "⚪", 0: "  "}


def build_report(team: dict) -> str:
    now      = datetime.now(TIMEZONE)
    cutoff   = (now - timedelta(hours=24)).astimezone(ZoneInfo("UTC"))
    issues   = team["issues"]["nodes"]
    team_name = team["name"]

    completed, in_progress, urgent, todo, overdue = [], [], [], [], []

    for issue in issues:
        stype    = issue["state"]["type"]
        assignee = (issue["assignee"] or {}).get("name", "Unassigned")
        priority = issue["priority"]
        updated  = datetime.fromisoformat(issue["updatedAt"].replace("Z", "+00:00"))
        due_raw  = issue.get("dueDate")  # "YYYY-MM-DD" or None

        item = {
            "id":       issue["identifier"],
            "title":    issue["title"],
            "state":    issue["state"]["name"],
            "assignee": assignee,
            "priority": priority,
            "updated":  updated,
        }

        # Overdue = has a due date in the past and not yet completed
        if due_raw and stype != "completed":
            due_date = datetime.strptime(due_raw, "%Y-%m-%d").date()
            if due_date < now.date():
                overdue.append(item)

        # Categorise by workflow state
        if stype == "completed" and updated >= cutoff:
            completed.append(item)
        elif stype == "started":
            in_progress.append(item)
        elif stype == "unstarted":
            todo.append(item)

        # Urgent = priority 1 or 2, still open
        if stype in ("started", "unstarted") and priority in (1, 2):
            urgent.append(item)

    def row(item: dict, show_priority: bool = False) -> str:
        icon     = PRIORITY_ICON.get(item["priority"], "  ") if show_priority else "•"
        title    = html.escape(item["title"])
        assignee = html.escape(item["assignee"])
        return f'  {icon} <code>[{item["id"]}]</code> {title} — <i>{assignee}</i>'

    day_str = now.strftime("%A, %b %d")
    parts = [f'📊 <b>{html.escape(team_name)} — Daily Standup</b>\n📅 {day_str}\n']

    if overdue:
        parts.append(f"⏰ <b>Overdue ({len(overdue)})</b>")
        for i in overdue[:10]:
            parts.append(row(i, show_priority=True))
        parts.append("")

    if urgent:
        parts.append(f"🚨 <b>Urgent / High Priority ({len(urgent)})</b>")
        for i in urgent[:10]:
            parts.append(row(i, show_priority=True))
        parts.append("")

    if completed:
        parts.append(f"✅ <b>Completed — last 24 h ({len(completed)})</b>")
        for i in completed[:10]:
            parts.append(row(i))
        parts.append("")

    if in_progress:
        parts.append(f"🔄 <b>In Progress ({len(in_progress)})</b>")
        for i in in_progress[:15]:
            parts.append(row(i))
        parts.append("")

    if todo:
        parts.append(f"📋 <b>Todo / Up Next ({len(todo)})</b>")
        for i in todo[:10]:
            parts.append(row(i, show_priority=True))
        parts.append("")

    if not any([completed, in_progress, urgent, todo, overdue]):
        parts.append("<i>No active issues found.</i>")
    else:
        parts.append(
            f"📈 <i>"
            f"{len(completed)} done · "
            f"{len(in_progress)} in progress · "
            f"{len(urgent)} urgent · "
            f"{len(todo)} todo · "
            f"{len(overdue)} overdue"
            f"</i>"
        )

    return "\n".join(parts)


# ── Bot handlers ───────────────────────────────────────────────────────────────

async def send_report(bot: Bot, chat_id: int | str) -> None:
    team = await fetch_issues()
    if not team:
        await bot.send_message(
            chat_id=chat_id,
            text="⚠️ Could not fetch data from Linear. Check your LINEAR_API_KEY.",
        )
        return
    msg = build_report(team)
    await bot.send_message(chat_id=chat_id, text=msg, parse_mode="HTML")
    logger.info("Report sent to chat %s", chat_id)


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    cid = update.effective_chat.id
    await update.message.reply_html(
        f"👋 I'm your <b>Linear standup bot</b>!\n\n"
        f"Your chat ID is: <code>{cid}</code>\n\n"
        f"➡️ Add this line to your <code>.env</code> file:\n"
        f"<code>TELEGRAM_CHAT_ID={cid}</code>\n\n"
        f"Then restart the bot — I'll send daily reports every weekday at 08:00 CET.\n\n"
        f"Use /report for an instant report right now."
    )


async def cmd_report(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text("⏳ Fetching report from Linear…")
    await send_report(context.bot, update.effective_chat.id)


async def scheduled_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    await send_report(context.bot, context.job.data)


# ── Entry point ────────────────────────────────────────────────────────────────

def main() -> None:
    app = Application.builder().token(TELEGRAM_TOKEN).build()

    app.add_handler(CommandHandler("start",  cmd_start))
    app.add_handler(CommandHandler("report", cmd_report))

    if TELEGRAM_CHAT_ID:
        app.job_queue.run_daily(
            scheduled_job,
            time=time(hour=8, minute=0, tzinfo=TIMEZONE),
            days=(0, 1, 2, 3, 4),          # Monday = 0 … Friday = 4
            data=int(TELEGRAM_CHAT_ID),
            name="daily_standup",
        )
        logger.info(
            "Daily standup scheduled at 08:00 CET, Mon–Fri → chat %s",
            TELEGRAM_CHAT_ID,
        )
    else:
        logger.warning(
            "TELEGRAM_CHAT_ID not set — daily schedule inactive.\n"
            "Send /start to the bot to get your chat ID, add it to .env, then restart."
        )

    logger.info("Bot is running…")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
