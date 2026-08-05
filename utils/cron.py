name=utils/cron.py
import os
import logging
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from dotenv import load_dotenv
from datetime import datetime, timedelta
from db.session import AsyncSessionLocal
from db.models import Attendance, Employee
from bot.telegram_utils import send_text_to_admins
from zoneinfo import ZoneInfo

load_dotenv()
logger = logging.getLogger(__name__)
scheduler = AsyncIOScheduler()
TZ = os.getenv("TIMEZONE", "Asia/Tashkent")

def setup_scheduler():
    # Weekly report every Sunday at 12:00 Asia/Tashkent
    scheduler.add_job(send_weekly_report, "cron", day_of_week="sun", hour=12, minute=0, timezone=TZ)
    scheduler.start()

async def send_weekly_report():
    """
    Compute last 7 days payroll for all employees, send to admins, then delete those attendance rows.
    """
    now = datetime.now(tz=ZoneInfo(TZ))
    week_ago = now - timedelta(days=7)
    async with AsyncSessionLocal() as session:
        q = await session.execute(
            """
            SELECT id, employee_id, amount_paid, penalty FROM attendance WHERE checkin_ts >= :since
            """,
            {"since": week_ago}
        )
        rows = q.fetchall()
        # simple aggregation
        totals = {}
        for r in rows:
            _, emp_id, amount, penalty = r
            if emp_id not in totals:
                totals[emp_id] = {"earned": 0, "penalty": 0}
            totals[emp_id]["earned"] += amount or 0
            totals[emp_id]["penalty"] += penalty or 0
        # format message
        lines = ["Haftalik hisobot:"]
        for emp_id, vals in totals.items():
            # fetch employee name
            emp_q = await session.execute("SELECT name FROM employees WHERE id = :id", {"id": emp_id})
            emp_row = emp_q.fetchone()
            name = emp_row[0] if emp_row else f"id:{emp_id}"
            net = vals["earned"] - vals["penalty"]
            lines.append(f"{name}: {net} soʻm (earned {vals['earned']} - penalty {vals['penalty']})")
        if len(lines) == 1:
            lines.append("Ushbu haftada yozuv topilmadi.")
        body = "\n".join(lines)
        await send_text_to_admins(body)
        # delete rows older than week (or those we just reported)
        await session.execute("DELETE FROM attendance WHERE checkin_ts >= :since", {"since": week_ago})
        await session.commit()