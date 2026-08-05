name=app/main.py
import os
import logging
from fastapi import FastAPI, Request
from aiogram import Bot, Dispatcher, types
from dotenv import load_dotenv
from bot.handlers import register_handlers
from db.session import init_db, engine, Base
from utils.cron import setup_scheduler
import asyncio

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
WEBHOOK_PATH = os.getenv("TELEGRAM_WEBHOOK_PATH", "/webhook/default")
WEBHOOK_URL = os.getenv("WEBHOOK_URL")  # e.g. https://your-app.onrender.com

if not TELEGRAM_BOT_TOKEN:
    raise RuntimeError("TELEGRAM_BOT_TOKEN is required in env")

bot = Bot(token=TELEGRAM_BOT_TOKEN)
dp = Dispatcher(bot)

app = FastAPI()

# Register handlers
register_handlers(dp)

@app.on_event("startup")
async def on_startup():
    # init DB (create tables if not exist)
    await init_db()
    # set webhook if WEBHOOK_URL is provided
    if WEBHOOK_URL:
        try:
            await bot.set_webhook(f"{WEBHOOK_URL}{WEBHOOK_PATH}")
            logger.info("Webhook set %s%s", WEBHOOK_URL, WEBHOOK_PATH)
        except Exception as e:
            logger.exception("Failed to set webhook: %s", e)
    setup_scheduler()

@app.on_event("shutdown")
async def on_shutdown():
    try:
        await bot.delete_webhook()
    finally:
        await bot.session.close()

@app.post(WEBHOOK_PATH)
async def telegram_webhook(request: Request):
    data = await request.json()
    update = types.Update.to_object(data)
    await dp.process_update(update)
    return {"ok": True}

@app.get("/health")
def health():
    return {"status": "ok"}