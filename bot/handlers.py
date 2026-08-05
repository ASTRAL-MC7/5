name=bot/handlers.py
import os
import logging
from aiogram import types, Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.dispatcher.filters.state import State, StatesGroup
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from utils.video import save_video_note_and_extract_frame
from bot.facepp import detect_and_add_face_async, search_face_async
from db.models import Employee, Attendance, PendingApproval
from db.session import AsyncSessionLocal
from sqlalchemy import select, update
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo
import asyncio

logger = logging.getLogger(__name__)

ADMIN_IDS = [int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()]
TZ = os.getenv("TIMEZONE", "Asia/Tashkent")
FACEPP_THRESHOLD = int(os.getenv("FACEPP_THRESHOLD", "80"))
PENALTY_AMOUNT = 30000  # so'm
RATE_NORMAL = 6500
RATE_OVERTIME = 7000

class EnrollStates(StatesGroup):
    waiting_for_photo = State()

def register_handlers(dp: Dispatcher):
    dp.register_message_handler(cmd_start, commands=["start"])
    # Only allow admin to call /enroll: check by ID
    dp.register_message_handler(cmd_enroll, commands=["enroll"])
    dp.register_message_handler(handle_photo_for_enroll, content_types=['photo'], state=EnrollStates.waiting_for_photo)
    dp.register_message_handler(handle_video_note, content_types=['video_note'])
    dp.register_callback_query_handler(admin_callback, lambda c: c.data and c.data.startswith(("approve|","reject|")))

async def cmd_start(message: types.Message):
    await message.reply("Salom! Attendance bot ishga tushdi. Video note yuboring (dumaloq video).")

async def cmd_enroll(message: types.Message):
    if message.from_user.id not in ADMIN_IDS:
        await message.reply("Bu komanda faqat adminlar uchun.")
        return
    args = message.get_args().split()
    if len(args) < 4:
        await message.reply("Format: /enroll <tg_id> <name> <start_HH:MM> <end_HH:MM>\nMasalan: /enroll 322389 Bobur 22:00 08:00")
        return
    tg_id, name, start_time_s, end_time_s = args[0], args[1], args[2], args[3]
    # validate times
    try:
        datetime.strptime(start_time_s, "%H:%M")
        datetime.strptime(end_time_s, "%H:%M")
    except Exception:
        await message.reply("Start/End time format xato. HH:MM 24-soat formatida kiriting.")
        return
    # store payload in state and ask for photo
    await message.reply(f"Enroll ma'lumot qabul qilindi: {name} ({tg_id}) {start_time_s}-{end_time_s}\nIltimos referens rasmni yuboring (yagona yuz mavjud bo'lsin).")
    state = Dispatcher.get_current().current_state(chat=message.chat.id, user=message.from_user.id)
    await state.update_data(enroll_payload={"tg_id": tg_id, "name": name, "start_time": start_time_s, "end_time": end_time_s})
    await EnrollStates.waiting_for_photo.set()

async def handle_photo_for_enroll(message: types.Message, state: FSMContext):
    data = await state.get_data()
    payload = data.get("enroll_payload")
    if not payload:
        await message.reply("Enroll ma'lumot topilmadi, /enroll bilan qayta boshlang.")
        await state.finish()
        return
    photo = message.photo[-1]
    file_id = photo.file_id
    # Download and run face detect + add
    frames = await save_video_note_and_extract_frame(file_id, is_photo=True)
    face_token = None
    if frames:
        try:
            # detect_and_add_face_async will upload image and add to faceset, returning face_token
            face_token = await detect_and_add_face_async(frames[0])
        except Exception as e:
            logger.exception("Face++ enroll failed: %s", e)
    # Save employee in DB
    async with AsyncSessionLocal() as session:
        emp = await session.execute(select(Employee).where(Employee.tg_id == payload["tg_id"]))
        emp_obj = emp.scalars().first()
        if emp_obj:
            # update
            emp_obj.name = payload["name"]
            emp_obj.start_time = payload["start_time"]
            emp_obj.end_time = payload["end_time"]
            if face_token:
                emp_obj.face_token = face_token
            emp_obj.face_image_file_id = file_id
        else:
            new = Employee(
                tg_id=str(payload["tg_id"]),
                name=payload["name"],
                start_time=payload["start_time"],
                end_time=payload["end_time"],
                face_token=face_token,
                face_image_file_id=file_id,
                active=True
            )
            session.add(new)
        await session.commit()
    await message.reply(f"{payload['name']} muvaffaqiyatli enroll qilingan. (admin tomonidan tekshirildi)")
    await state.finish()
    # cleanup temp frames
    for p in frames:
        try:
            os.remove(p)
        except:
            pass

async def handle_video_note(message: types.Message):
    user = message.from_user
    file_id = message.video_note.file_id
    # Extract frames (use same util for photos & video_notes)
    frame_paths = await save_video_note_and_extract_frame(file_id, is_photo=False)
    matched_employee = None
    match_score = 0
    # Try to find a matching employee via Face++
    for frame in frame_paths:
        try:
            res = await search_face_async(frame)
        except Exception as e:
            logger.exception("Face++ search error: %s", e)
            res = None
        if not res:
            continue
        # res expected: { 'candidates': [ {'face_token':..., 'confidence':...}, ... ] }
        candidates = res.get("candidates", []) if isinstance(res, dict) else []
        if not candidates:
            continue
        # take best candidate
        best = max(candidates, key=lambda c: c.get("confidence", 0))
        score = best.get("confidence", 0)
        if score >= FACEPP_THRESHOLD:
            # find employee by face_token
            face_token = best.get("face_token")
            async with AsyncSessionLocal() as session:
                r = await session.execute(select(Employee).where(Employee.face_token == face_token))
                emp = r.scalars().first()
                if emp:
                    matched_employee = emp
                    match_score = score
                    break
    # cleanup frames
    for p in frame_paths:
        try:
            os.remove(p)
        except:
            pass
    if matched_employee:
        # create checkin or checkout depending on existing open attendance
        now = datetime.now(tz=ZoneInfo(TZ))
        async with AsyncSessionLocal() as session:
            # find last attendance with null checkout for this employee today (or overall)
            q = await session.execute(select(Attendance).where(Attendance.employee_id == matched_employee.id, Attendance.checkout_ts == None).order_by(Attendance.id.desc()))
            open_att = q.scalars().first()
            if open_att is None:
                # create checkin
                att = Attendance(employee_id=matched_employee.id, checkin_ts=now, checkin_file_id=file_id)
                # check penalty for late: compare now to expected start_time for today (consider shifts that cross midnight)
                # compute shift start datetime for today (or yesterday if start > end)
                st = datetime.strptime(matched_employee.start_time, "%H:%M").time()
                en = datetime.strptime(matched_employee.end_time, "%H:%M").time()
                # find the shift start datetime for this checkin
                shift_start_dt = get_shift_start_datetime(now, st, en)
                # penalty if now > shift_start_dt + 30 minutes
                if now > (shift_start_dt + timedelta(minutes=30)):
                    att.penalty = PENALTY_AMOUNT
                session.add(att)
                await session.commit()
                await session.refresh(att)
                await message.reply(f"Xush kelibsiz, {matched_employee.name}!")
            else:
                # treat as checkout for that open attendance: fill checkout_ts and compute pay
                open_att.checkout_ts = now
                open_att.checkout_file_id = file_id
                # compute duration in minutes floored to full minutes
                delta = open_att.checkout_ts - open_att.checkin_ts
                duration_minutes = int(delta.total_seconds() // 60)
                open_att.duration_minutes = duration_minutes
                paid_hours = duration_minutes // 60  # floor
                overtime_hours = 0
                if paid_hours > 9:
                    overtime_hours = paid_hours - 9
                    normal_hours = 9
                else:
                    normal_hours = paid_hours
                amount = normal_hours * RATE_NORMAL + overtime_hours * RATE_OVERTIME
                open_att.paid_hours = paid_hours
                open_att.overtime_hours = overtime_hours
                open_att.amount_paid = amount
                await session.commit()
                # notify employee immediately
                total_amount = amount - (open_att.penalty or 0)
                await message.reply(f"Siz bugun {total_amount} soʻm ishladingiz. Kuningiz hayrli boʻlsin.")
        return
    # If not matched or multiple faces -> send to admins for manual approve
    # create a PendingApproval row and notify admins
    async with AsyncSessionLocal() as session:
        pa = PendingApproval(requester_tg_id=str(user.id), video_file_id=file_id, created_at=datetime.now(tz=ZoneInfo(TZ)), processed=False)
        session.add(pa)
        await session.commit()
        await session.refresh(pa)
        pending_id = pa.id
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton("Tasdiqlash", callback_data=f"approve|{pending_id}"))
    kb.add(InlineKeyboardButton("Rad etish", callback_data=f"reject|{pending_id}"))
    caption = f"Yuz aniqlanmadi yoki bir nechta yuz. user_id={user.id}, ismi: @{user.username or 'no_username'}"
    # forward for each admin: send video_note + message with inline kb
    for admin in ADMIN_IDS:
        try:
            await Dispatcher.get_current().bot.send_message(admin, caption, reply_markup=kb)
            await Dispatcher.get_current().bot.send_video_note(admin, file_id)
        except Exception as e:
            logger.exception("Failed to notify admin %s: %s", admin, e)
    await message.reply("Sizning videongiz adminlarga yuborildi. Iltimos kuting.")

def get_shift_start_datetime(now_dt: datetime, start_time: time, end_time: time) -> datetime:
    """
    Determine the shift start datetime for the given 'now' timestamp and shift times.
    Handles overnight shifts (start > end).
    """
    today = now_dt.date()
    start_dt = datetime.combine(today, start_time, tzinfo=now_dt.tzinfo)
    end_dt = datetime.combine(today, end_time, tzinfo=now_dt.tzinfo)
    if start_time <= end_time:
        # normal same-day shift
        return start_dt
    else:
        # overnight shift: start is today at start_time, end is tomorrow
        # If now is before end_time, it belongs to the shift that started yesterday
        if now_dt.time() < end_time:
            # shift started yesterday
            start_dt = start_dt - timedelta(days=1)
        return start_dt

async def admin_callback(callback: types.CallbackQuery):
    data = callback.data or ""
    parts = data.split("|")
    if len(parts) < 2:
        await callback.answer("Noma'lum tugma")
        return
    action = parts[0]
    pending_id = int(parts[1])
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Siz admin emassiz", show_alert=True)
        return
    async with AsyncSessionLocal() as session:
        pq = await session.execute(select(PendingApproval).where(PendingApproval.id == pending_id))
        pending = pq.scalars().first()
        if not pending:
            await callback.answer("Topilmadi yoki allaqachon qayta ishlangan")
            await callback.message.edit_reply_markup(None)
            return
        if pending.processed:
            await callback.answer("Allaqachon qayta ishlangan")
            await callback.message.edit_reply_markup(None)
            return
        if action == "approve":
            # create attendance record as checkin for requester (admin approved)
            now = datetime.now(tz=ZoneInfo(TZ))
            att = Attendance(employee_id=None, checkin_ts=now, checkin_file_id=pending.video_file_id, notes=f"Admin approved. requester_id={pending.requester_tg_id}")
            # try to map employee by tg_id if exists
            empq = await session.execute(select(Employee).where(Employee.tg_id == pending.requester_tg_id))
            emp = empq.scalars().first()
            if emp:
                att.employee_id = emp.id
                # set penalty if necessary
                st = datetime.strptime(emp.start_time, "%H:%M").time()
                en = datetime.strptime(emp.end_time, "%H:%M").time()
                shift_start_dt = get_shift_start_datetime(now, st, en)
                if now > (shift_start_dt + timedelta(minutes=30)):
                    att.penalty = PENALTY_AMOUNT
            session.add(att)
            pending.processed = True
            pending.processed_by = str(callback.from_user.id)
            await session.commit()
            # notify requester
            try:
                await callback.bot.send_message(int(pending.requester_tg_id), "Xush kelibsiz! (admin tasdiqladi)")
            except:
                pass
            await callback.answer("Tasdiqlandi")
            await callback.message.edit_reply_markup(None)
        elif action == "reject":
            pending.processed = True
            pending.processed_by = str(callback.from_user.id)
            await session.commit()
            try:
                await callback.bot.send_message(int(pending.requester_tg_id), "Kechirasiz, yuz aniqlanmadi yoki tasdiqlanmadi.")
            except:
                pass
            await callback.answer("Rad etildi")
            await callback.message.edit_reply_markup(None)
        else:
            await callback.answer("Noma'lum amal")