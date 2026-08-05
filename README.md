name=README.md
# Attendance Bot (Telegram video_note + Face++)

Bu repo Telegram video_note (circular video) orqali xodimlarning check-in/check-out jarayonini boshqaradi, Face++ bilan yuzni tekshiradi, adminga qo'lda tasdiqlash imkoniyatini beradi va haftalik hisobot yuboradi.

Asosiy xususiyatlar:
- Video_note (dumaloq) dan frame olib Face++ ga yuborish.
- /enroll (faqat admin) — enroll uchun referens rasm so'raladi, Face++ faceset ga qo'shiladi.
- Avtomatik match: agar Face++ natijasi threshold dan yuqori bo'lsa — avtomatik qabul.
- Agar aniqlanmasa yoki bir nechta yuz bo'lsa — adminlarga video yuboriladi va inline tugma orqali "Tasdiqlash"/"Rad etish".
- Kechikish: agar smena boshlanishidan 30+ daqiqa kech kelsa — 30 000 soʻm jarima.
- Ish haqi: 6500 soʻm/soat; 9 soatdan ortiq bo‘lsa ortiqchi soatlari 7000 soʻm/soat. Soatlarning kasr qismi hisobga olinmaydi (floor).
- Haftalik hisobot: har yakshanba 12:00 (Asia/Tashkent) adminlarga yuboriladi va hisobotdan keyin ushbu yozuvlar bazadan o'chiriladi.

Quick start
1. Clone repo.
2. Fill environment variables in Render or local .env (DO NOT commit .env to git).
3. Build Docker image (Dockerfile mavjud) va deploy (Render recommended).
4. Set Telegram webhook (ayarlar README ostida berilgan).

Muammolar bo'lsa yoki sozlash kerak bo'lsa, menga xabar bering — men yordam beraman.