name=bot/telegram_utils.py
import os
from aiogram import Bot
from dotenv import load_dotenv
load_dotenv()
ADMIN_IDS = [int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()]
BOT = Bot(token=os.getenv("TELEGRAM_BOT_TOKEN"))

async def send_text_to_admins(text: str):
    for admin in ADMIN_IDS:
        try:
            await BOT.send_message(admin, text)
        except:
            pass