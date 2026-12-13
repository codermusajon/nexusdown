# NexusDown Telegram bot

Saytning o'sha servislari (`downloader/services.py`) ustida ishlaydigan aiogram 3 bot.
Sayt bilan bitta ma'lumotlar bazasidan foydalanadi: limitlar (`SiteSettings.free_daily_limit`),
kunlik hisob (`DailySearchTracker`, `tg_<id>`) va yuklashlar tarixi (`DownloadRecord`, `guest_id = tg_<id>`)
sayt admin panelida ham ko'rinadi.

## Imkoniyatlar

| Foydalanuvchi yuboradi | Bot nima qiladi |
| --- | --- |
| YouTube havolasi | Sifatlar ro'yxati (1080p dan yuqorisi faqat Premium), 🎵 MP3, 🎧 Shazam |
| Instagram / TikTok / X / Facebook ... havolasi | Videoni darhol yuboradi; karusel — albom qilib |
| Google Drive / Docs havolasi | Fayl yoki eksport (PDF, DOCX, XLSX ...) hujjat qilib |
| Ovozli xabar, audio, video, dumaloq video | **Shazam**: qo'shiq nomi, ijrochi, albom, muqova + ⬇️ MP3 |
| Oddiy matn | YouTube'dan musiqa qidiradi, tanlanganini MP3 qilib beradi |
| Rasmlar | Yig'adi, «📄 PDF yaratish» bosilganda bitta PDF |

Bir marta yuborilgan fayl `CachedTelegramFile` da saqlanadi va keyingi safar qayta
yuklanmasdan `file_id` orqali darhol yuboriladi.

Buyruqlar: `/start`, `/help`, `/me`, `/history`, `/premium`, `/cancel`.
Admin (`BOT_ADMIN_IDS`): `/admin`, `/stats`, `/premium_add <id> [kun]`, `/premium_del <id>`,
`/ban <id>`, `/unban <id>`, `/setlimit <son>`, `/broadcast` (xabarga reply qilib).

## Ishga tushirish

1. @BotFather'da bot yarating va tokenni `.env` ga yozing (namuna: `.env.example`):
   ```
   BOT_TOKEN=123456:ABC...
   BOT_ADMIN_IDS=111111111
   ```
2. Kutubxonalar va migratsiya:
   ```
   pip install -r requirements.txt
   python manage.py migrate
   ```
3. Botni ishga tushirish (long polling, alohida jarayon):
   ```
   python manage.py runbot
   ```

4. Bot profili (tavsif va qisqa tavsif `bot/texts.py` dan, avatar ixtiyoriy):
   ```
   python manage.py setup_bot_profile --photo avatar.png
   ```
   Bo'sh chatdagi banner rasmni (Description Picture, 640×360) Bot API qo'ya olmaydi:
   @BotFather → /mybots → bot → Edit Bot → Edit Description Picture.

ffmpeg kerak (MP3, Shazam uchun audio kesish). Tizimda bo'lmasa `imageio-ffmpeg`
paketi ichidagi statik ffmpeg avtomatik ishlatiladi.

## Cheklovlar

- Oddiy `api.telegram.org` orqali bot **50 MB** gacha fayl yubora oladi va foydalanuvchi
  yuborgan **20 MB** gacha faylni o'qiy oladi. Kattaroq fayllar uchun o'zingizning
  [Bot API serveringizni](https://github.com/tdlib/telegram-bot-api) ko'tarib,
  `TELEGRAM_API_SERVER=http://127.0.0.1:8081` qiling — chegara 2 GB ga ko'tariladi.
- Shazam `shazamio` (Shazam'ning norasmiy API'si) orqali ishlaydi: kalit kerak emas,
  lekin Shazam API'ni o'zgartirsa, `pip install -U shazamio` kerak bo'ladi.
- YouTube tez-tez o'zgaradi: yuklash to'xtasa, avval `pip install -U "yt-dlp[default]"`.

## Testlar

```
python manage.py test telegram_bot
```
Testlar haqiqiy Telegram'ga ulanmaydi: soxta Bot API sessiyasi orqali handlerlarni
to'liq oqimda tekshiradi.
