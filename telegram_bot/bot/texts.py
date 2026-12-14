"""All user-facing bot text (Uzbek, HTML parse mode)."""

# Bot profile (python manage.py setup_bot_profile). Plain text, no HTML.
# Shown in an empty chat under "What can this bot do?" (max 512 characters).
BOT_DESCRIPTION = (
    "📥 NexusDown — video, musiqa va fayllarni tez yuklab beruvchi bot.\n\n"
    "🎬 YouTube, Instagram, TikTok, Facebook, X, Pinterest — havolani yuboring, video yoki rasmni oling\n"
    "🎵 Istalgan videodan MP3\n"
    "🎧 Shazam — ovozli xabar yoki videodagi qo'shiqni topadi\n"
    "🔎 Qo'shiq nomi bo'yicha qidirish\n"
    "📄 Rasmlardan PDF\n"
    "📂 Google Drive va Docs fayllari\n\n"
    "Boshlash uchun «Start» tugmasini bosing 👇"
)
# Profile "About" text and link previews (max 120 characters).
BOT_SHORT_DESCRIPTION = "YouTube, Instagram, TikTok'dan video va MP3 yuklash. Shazam, musiqa qidirish, rasm → PDF."

START = (
    "👋 Assalomu alaykum, <b>{name}</b>!\n\n"
    "<b>NexusDown</b> botiga xush kelibsiz. Men quyidagilarni qila olaman:\n\n"
    "📥 <b>Video va rasm yuklash</b> — YouTube, Instagram, TikTok, Facebook, X (Twitter), "
    "Pinterest va boshqa saytlardagi havolani yuboring.\n"
    "🎵 <b>MP3 yuklash</b> — har qanday video havolasidan audioni ajratib beraman.\n"
    "🎧 <b>Shazam</b> — ovozli xabar, audio, video yoki dumaloq video yuboring, qo'shiqni topib beraman.\n"
    "🔎 <b>Musiqa qidirish</b> — qo'shiq yoki ijrochi nomini yozing.\n"
    "📄 <b>Rasm → PDF</b> — rasmlarni yuboring va bitta PDF qilib oling.\n"
    "📂 <b>Google Drive / Docs</b> — ochiq fayl havolasini yuboring.\n\n"
    "Boshlash uchun havola yoki qo'shiq nomini yuboring 👇"
)

HELP = (
    "<b>Qanday foydalaniladi?</b>\n\n"
    "1️⃣ <b>Havola yuboring</b> — bot sifatlarni ko'rsatadi, keraklisini tanlang.\n"
    "2️⃣ <b>Ovozli xabar / audio / video yuboring</b> — Shazam qo'shiqni aniqlaydi va MP3 yuklab beradi.\n"
    "3️⃣ <b>Qo'shiq nomini yozing</b> — masalan: <i>Shahzoda Ayt</i>.\n"
    "4️⃣ <b>Rasmlar yuboring</b> — so'ng «📄 PDF yaratish» tugmasini bosing.\n\n"
    "<b>Buyruqlar:</b>\n"
    "/me — mening limitim va maqomim\n"
    "/history — oxirgi yuklashlar\n"
    "/premium — Premium haqida\n"
    "/cancel — joriy amalni bekor qilish\n\n"
    "Bepul foydalanuvchilar kuniga <b>{limit}</b> ta qidiruv qila oladi "
    "(havola yoki qo'shiq qidiruvi). Shazam bepul.\n"
    "Savollar bo'yicha: {support}"
)

PREMIUM_INFO = (
    "👑 <b>Premium</b>\n\n"
    "• Cheksiz kunlik qidiruvlar\n"
    "• 1080p dan yuqori sifat (2K, 4K)\n\n"
    "Premium olish uchun admin bilan bog'laning: {support}\n"
    "Telegram ID raqamingizni yuboring: <code>{tg_id}</code>"
)

ME = (
    "👤 <b>Profil</b>\n\n"
    "ID: <code>{tg_id}</code>\n"
    "Maqom: {status}\n"
    "Bugungi qidiruvlar: <b>{used}</b> / {limit}\n"
    "Jami yuklashlar: {downloads}\n"
    "Shazam: {shazam}"
)
STATUS_PREMIUM = "👑 Premium"
STATUS_PREMIUM_UNTIL = "👑 Premium ({date} gacha)"
STATUS_FREE = "Bepul"
UNLIMITED = "cheksiz"

LIMIT_REACHED = (
    "⛔️ Bugungi limit tugadi ({limit} ta qidiruv).\n\n"
    "Ertaga yana urinib ko'ring yoki cheksiz qidiruvlar uchun Premium oling: /premium"
)

BUSY = "⏳ Oldingi so'rovingiz hali bajarilmoqda. Biroz kuting."
THROTTLED = "🐢 Juda ko'p so'rov yuborildi. Bir ozdan keyin qayta urinib ko'ring."
EXPIRED = "⌛️ Bu tugma eskirgan. Havolani qayta yuboring."

INSPECTING = "🔎 Havola tekshirilmoqda..."
BAD_URL = "❌ Yaroqsiz yoki qo'llab-quvvatlanmaydigan havola."
INSPECT_FAILED = "❌ {error}"
NOTHING_FOUND = "❌ Bu havoladan yuklab olinadigan media topilmadi."
CHOOSE_FORMAT = "⬇️ Kerakli formatni tanlang:"
DOWNLOADING = "⏳ Yuklab olinmoqda..."
UPLOADING = "📤 Telegramga yuborilmoqda..."
DOWNLOAD_FAILED = "❌ Yuklab bo'lmadi. Boshqa sifatni tanlang yoki keyinroq urinib ko'ring."
TOO_BIG = (
    "⚠️ Fayl juda katta ({size} MB). Telegram bot orqali {limit} MB gacha yuborish mumkin.\n"
    "Pastroq sifatni yoki MP3 ni tanlang."
)
BTN_LINK = "🔗 Yuklab olish linki"
LINK_READY = "🔗 <b>{title}</b> ({size} MB)\nBrauzerda yuklab olish linki. {hours} soat amal qiladi."
LINK_ONLY = (
    "📦 <b>{title}</b> — {size} MB. Telegram bot orqali {limit} MB gacha yuborish mumkin, "
    "shuning uchun uni brauzerda yuklab oling.\nLink {hours} soat amal qiladi."
)
LINK_AFTER_FAIL = "⚠️ Telegramga yuborib bo'lmadi, lekin fayl tayyor: brauzerda yuklab oling ({hours} soat amal qiladi)."
TOO_BIG_ALERT = "Bu sifat {limit} MB dan katta. Pastroq sifatni tanlang."
PREMIUM_ONLY_ALERT = "👑 1080p dan yuqori sifat faqat Premium uchun. /premium"
CAPTION_FOOTER = "\n\n📥 @{bot_username}"

GDRIVE_CHOOSE = "📂 <b>{title}</b>\n{kind}\n\nFormatni tanlang:"
GDRIVE_LINK = "⚠️ Fayl {limit} MB dan katta, uni to'g'ridan-to'g'ri Google'dan yuklab oling:\n{url}"

# Shazam / music
RECOGNIZING = "🎧 Musiqa aniqlanmoqda..."
NOT_RECOGNIZED = (
    "😔 Musiqa aniqlanmadi.\n\n"
    "Qo'shiq aniq eshitiladigan 10–15 soniyalik parcha yuboring (shovqinsiz bo'lsa yaxshi)."
)
FILE_TOO_BIG_FOR_BOT = (
    "⚠️ Fayl {limit} MB dan katta, bot uni ocha olmaydi.\n"
    "Qisqaroq parcha yuboring yoki video havolasini yuboring."
)
TRACK = "🎵 <b>{title}</b>\n👤 {artist}"
TRACK_ALBUM = "\n💿 {album}"
TRACK_YEAR = "\n📅 {year}"
TRACK_GENRE = "\n🏷 {genre}"
SEARCHING = "🔎 Qidirilmoqda..."
SEARCH_EMPTY = "😔 «{query}» bo'yicha hech narsa topilmadi."
SEARCH_RESULTS = "🔎 <b>{query}</b>\n\n{lines}\n\nYuklab olish uchun raqamni tanlang 👇"
QUERY_TOO_SHORT = "✍️ Qo'shiq yoki ijrochi nomini kamida 2 ta harf bilan yozing."
SONG_NOT_FOUND_ON_YT = "😔 Bu qo'shiqning audiosini topa olmadim."

# Images -> PDF
PDF_COLLECTED = "🖼 <b>{count}</b> ta rasm qabul qilindi.\nYana yuborishingiz yoki PDF yaratishingiz mumkin."
PDF_MAX = "⚠️ Bitta PDF uchun ko'pi bilan {max} ta rasm. PDF yarating yoki /cancel bosing."
PDF_EMPTY = "🖼 Avval rasmlarni yuboring."
PDF_MAKING = "⏳ PDF tayyorlanmoqda..."
PDF_FAILED = "❌ PDF yaratib bo'lmadi. Rasmlarni qayta yuborib ko'ring."
PDF_CLEARED = "🗑 Rasmlar o'chirildi."
CANCELLED = "✅ Bekor qilindi."

HISTORY_EMPTY = "📭 Hali hech narsa yuklamagansiz."
HISTORY_TITLE = "🕘 <b>Oxirgi yuklashlar</b>\n\n"

UNKNOWN = "🤔 Havola, qo'shiq nomi, rasm yoki audio yuboring. Yordam: /help"
ERROR = "⚠️ Kutilmagan xatolik yuz berdi. Qayta urinib ko'ring."

# Buttons
BTN_AUDIO = "🎵 MP3"
BTN_SHAZAM = "🎧 Musiqani aniqlash"
BTN_DOWNLOAD_MP3 = "⬇️ MP3 yuklab olish"
BTN_PDF_A4 = "📄 PDF yaratish (A4)"
BTN_PDF_FIT = "📄 PDF (asl o'lcham)"
BTN_PDF_CLEAR = "🗑 Tozalash"

BTN_APP_CODE = "📲 Ilova kodi"
BTN_REFRESH_CODE = "🔄 Kodni yangilash"
APP_CODE = (
    "📲 <b>Ilovaga kirish kodi</b>\n\n"
    "<code>{code}</code>\n"
    "⏳ 10 daqiqa amal qiladi. Kodni hech kimga bermang.\n\n"
    "NexusDown ilovasini oching va shu kodni kiriting.\n"
    '<a href="https://f0521.55fh.xyz/app/">Ilovani yuklab olish</a>'
)
APP_CODE_FAILED = "Kodni yaratib bo‘lmadi. Birozdan so‘ng qayta urinib ko‘ring."
