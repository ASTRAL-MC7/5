name=utils/video.py
import os
import tempfile
import subprocess
import logging
from aiogram import Bot
from dotenv import load_dotenv
import asyncio
from typing import List

load_dotenv()
FFMPEG = os.getenv("FFMPEG_BINARY", "ffmpeg")
TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

logger = logging.getLogger(__name__)
_bot = None

async def _get_bot():
    global _bot
    if _bot is None:
        _bot = Bot(token=TELEGRAM_TOKEN)
    return _bot

async def save_video_note_and_extract_frame(file_id: str, is_photo: bool = False) -> List[str]:
    """
    Download a Telegram file (photo or video_note) and extract one frame (middle-ish).
    Returns list of extracted frame file paths.
    Caller must remove files when done.
    """
    bot = await _get_bot()
    file = await bot.get_file(file_id)
    file_path = file.file_path
    tmp_dir = tempfile.mkdtemp(prefix="att_")
    # derive extension
    local_video = os.path.join(tmp_dir, os.path.basename(file_path))
    await bot.download_file(file_path, destination=local_video)
    # If it's a photo (we used same util), just return the downloaded file path
    frames = []
    if is_photo:
        # convert to jpg if not already
        out_path = os.path.join(tmp_dir, "frame.jpg")
        try:
            subprocess.run([FFMPEG, "-y", "-i", local_video, "-vframes", "1", out_path], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except Exception:
            # fallback: copy
            out_path = local_video
        frames.append(out_path)
        return frames
    # For video_note: try to find duration (ffprobe) then extract center frame
    # default fallback: extract frame at 0.5s
    try:
        # get duration via ffprobe
        cmd = [
            "ffprobe", "-v", "error", "-show_entries",
            "format=duration", "-of",
            "default=noprint_wrappers=1:nokey=1", local_video
        ]
        proc = subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        duration_s = float(proc.stdout.strip())
    except Exception:
        duration_s = 2.0
    # pick middle or at 1 second if very short
    ss = max(0.5, duration_s / 2.0)
    out1 = os.path.join(tmp_dir, "frame1.jpg")
    try:
        subprocess.run([FFMPEG, "-y", "-ss", str(ss), "-i", local_video, "-vframes", "1", out1], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        frames.append(out1)
    except Exception:
        # fallback try 0.5s
        out1b = os.path.join(tmp_dir, "frame0.jpg")
        subprocess.run([FFMPEG, "-y", "-ss", "0.5", "-i", local_video, "-vframes", "1", out1b], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        frames.append(out1b)
    return frames