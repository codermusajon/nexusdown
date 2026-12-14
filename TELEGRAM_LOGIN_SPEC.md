# NexusDown v1.6 — Telegram-login + Premium sync (Codex uchun to'liq spec)

> **Qisqacha (UZ):** Ilovaga kirish **majburiy** bo'ladi. Foydalanuvchi @nexusdownbot dan **kod** oladi, ilovaga kiritadi — ilova serverdan **token** oladi va ichkariga kiradi. Admin Telegramda premium bersa, ilovada ham **reklamasiz** bo'ladi. **1 Telegram akkaunt = 1 qurilma** (yangi qurilmada kirsa, eskisi chiqib ketadi). Ilovaga **"Chiqish"** tugmasi qo'shiladi. Yuklab olish baribir **telefonda** qoladi — server faqat kirish/premium uchun, shuning uchun YouTube IP-bloki qaytmaydi.

Bu hujjat Codex uchun amalga oshirish shartnomasi (API kontrakti). 3 qism: **Server (Django)**, **Bot (aiogram)**, **Ilova (Android/Compose)**. Qismlar faqat shu yerdagi JSON kontrakt orqali bog'lanadi.

---

## 0. Qat'iy qarorlar (locked)

1. **Login majburiy** — token bo'lmasa ilovadan foydalanib bo'lmaydi (o'tkazib yuborish yo'q).
2. **Premium hozir admin qo'lda** beradi (`TelegramUser.is_premium` orqali — mavjud `/premium_add`, `/premium_del`, Django admin). To'lov integratsiyasi keyin; hozir qilinmaydi.
3. **1 Telegram akkaunt = 1 qurilma.** Yangi qurilma kirsa — eski qurilmaning tokeni bekor bo'ladi (latest login wins).
4. **Yuklab olish o'zgarmaydi** — yt-dlp telefonда ishlaydi. Server faqat auth/premium.
5. Baza URL: `https://f0521.55fh.xyz`. Bot: `@nexusdownbot` (`https://t.me/nexusdownbot`).

---

## 1. Arxitektura / oqim

```
[Bot]  /code  ──> kod yaratadi (DB: AppLoginCode), foydalanuvchiga 6 xonali kodni ko'rsatadi
[Ilova] LoginScreen: "Botni ochish" (t.me/nexusdownbot) + kod kiritish
[Ilova] POST /api/app/redeem {code, device_id}  ──> {token, premium, ...}
[Ilova] tokenni saqlaydi, ichkariga kiradi
[Ilova] har ochilishda POST /api/app/status {token} ──> {valid, premium, premium_expires_at}
        valid=false (qurilma almashgan / logout) ──> tokenni o'chirib LoginScreen
[Admin] Django admin yoki /premium_add ──> is_premium=true ──> keyingi /status da premium=true
[Ilova] "Chiqish": POST /api/app/logout {token}, tokenni o'chiradi ──> LoginScreen
```

---

## 2. SERVER — Ma'lumot modeli

Fayl: `telegram_bot/models.py`. `TelegramUser` o'zgarmaydi (allaqachon `is_premium`, `premium_expires_at`, `is_premium_active`, `is_admin` bor). Ikki yangi model:

```python
import secrets
from django.utils import timezone
from datetime import timedelta

class AppLoginCode(models.Model):
    """Botда yaratilgan, ilovaga kirish uchun qisqa muddatli kod. Har foydalanuvchida
    bir vaqtda bitta faol kod bo'ladi (yangilash eskisini bekor qiladi)."""
    telegram_user = models.ForeignKey(TelegramUser, on_delete=models.CASCADE, related_name='login_codes')
    code = models.CharField(max_length=8, db_index=True)        # 6 xonali raqam, masalan "043918"
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)       # redeem bo'lганда to'ldiriladi
    attempts = models.PositiveSmallIntegerField(default=0)      # noto'g'ri urinishlar

    @property
    def is_valid(self):
        return self.used_at is None and timezone.now() <= self.expires_at

    @staticmethod
    def issue(user, ttl_minutes=10):
        # Avvalgi faol kodlarni bekor qilish
        AppLoginCode.objects.filter(telegram_user=user, used_at__isnull=True).update(used_at=timezone.now())
        code = f"{secrets.randbelow(1_000_000):06d}"
        return AppLoginCode.objects.create(
            telegram_user=user, code=code,
            expires_at=timezone.now() + timedelta(minutes=ttl_minutes),
        )

class AppDevice(models.Model):
    """Ilovaga kirgan qurilma. Bir foydalanuvchida bir vaqtda bitta faol qurilma."""
    telegram_user = models.ForeignKey(TelegramUser, on_delete=models.CASCADE, related_name='devices')
    device_id = models.CharField(max_length=128)               # ilova yaratgan barqaror UUID
    token = models.CharField(max_length=64, unique=True, db_index=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(default=timezone.now)

    @staticmethod
    def bind(user, device_id):
        # 1 akkaunt = 1 qurilma: eski qurilmalarni o'chirish
        AppDevice.objects.filter(telegram_user=user, active=True).update(active=False)
        return AppDevice.objects.create(
            telegram_user=user, device_id=device_id, token=secrets.token_hex(32), active=True,
        )
```

Migratsiya: `python manage.py makemigrations telegram_bot && migrate`.

Django admin (`telegram_bot/admin.py`): ikkala modelni ro'yxatdan o'tkazish (read-only ko'rish yetarli).

---

## 3. SERVER — API endpointlar

Yangi fayllar: `telegram_bot/api.py` (view'lar), `telegram_bot/api_urls.py` (urlpatterns).

`config/urls.py` — **`downloader.urls` catch-all'dан OLDIN** qo'shish:
```python
urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/app/', include('telegram_bot.api_urls')),   # <-- YANGI, '' include'dan oldin
    path('', include('downloader.urls')),
]
```

Umumiy qoidalar:
- Hammasi **POST**, `Content-Type: application/json`, javob JSON.
- **CSRF-exempt** (`@csrf_exempt`) — bu ilova API'si, cookie ishlatmaydi. `View`/`JsonResponse` yoki DRF bo'lmasa oddiy `json.loads(request.body)`.
- Xatoda ham doim JSON qaytarish (ilova JSON kutadi).
- Auth = `token` (opaque), body yoki `Authorization: Bearer <token>` — body ishlatamiz (sodda).

### 3.1 `POST /api/app/redeem`
Kodni tokenga almashtirish, qurilmani bog'lash.

Request:
```json
{ "code": "043918", "device_id": "a1b2c3-...", "app_version": "1.6" }
```
Logika: `AppLoginCode` ni `code` bo'yicha oxirgisini top; `is_valid` tekshir; noto'g'ri bo'lsa `attempts += 1`; ≥5 urinishdan keyin kodni bekor qil. To'g'ri bo'lsa: `used_at=now`, `AppDevice.bind(user, device_id)`, javob.

Javob 200:
```json
{
  "ok": true,
  "token": "9f3c...64hex",
  "telegram_id": 12345678,
  "name": "@username yoki to'liq ism",
  "premium": true,
  "premium_expires_at": "2026-12-31T23:59:59Z"   // yoki null
}
```
Javob 400 (noto'g'ri/muddati o'tgan/ko'p urinish):
```json
{ "ok": false, "error": "invalid_code" }   // yoki "expired_code", "too_many_attempts"
```
`premium` = `user.is_premium_active`. `premium_expires_at` = `user.premium_expires_at` (ISO-8601, UTC `Z`), admin bo'lsa yoki muddatsiz bo'lsa `null`.

### 3.2 `POST /api/app/status`
Har ochilishda premium sinxron + token tekshirish.

Request: `{ "token": "9f3c..." }`

Logika: `AppDevice` ni `token` + `active=True` bo'yicha top. Topilmasa (qurilma almashgan yoki logout) → 401. Topilsa `last_seen_at=now`, javob.

Javob 200:
```json
{ "valid": true, "premium": true, "premium_expires_at": null, "name": "@username" }
```
Javob 401:
```json
{ "valid": false }
```

### 3.3 `POST /api/app/logout`
Request: `{ "token": "9f3c..." }` — `AppDevice.active=False`. Javob `{ "ok": true }` (token noma'lum bo'lsa ham 200).

---

## 4. SERVER — Premium (mavjud, o'zgarmaydi)

Admin premiumни shu yo'llar bilan beradi (hammasi tayyor): botда `/premium_add`, `/premium_del`, yoki Django admin'da `TelegramUser.is_premium` / `premium_expires_at`. `is_premium_active` muddat va admin holatini o'zi hisoblaydi. `/status` va `/redeem` shuni qaytaradi — **qo'shimcha ish shart emas**.

---

## 5. BOT — Kod olish / yangilash

Fayllar: yangi router `telegram_bot/bot/handlers/account.py` (yoki `common.py` ichiga), `telegram_bot/bot/handlers/__init__.py` dagi `routers` ga qo'shish; `keyboards.py`, `texts.py`; `app.py` dagi `COMMANDS`.

Talablar:
- **`/code` buyrug'i** va **"📲 Ilova kodi"** harakati: `AppLoginCode.issue(user)` → kodni ko'rsatuvchi xabar. Xabar ostida inline tugma **"🔄 Kodni yangilash"** (callback → yangi kod, eski xabarni edit qiladi).
- Xabar matni (UZ, `texts.py`), misol:
  ```
  📲 <b>Ilovaga kirish kodi</b>

  Kod: <code>043918</code>
  ⏳ 10 daqiqa amal qiladi.

  NexusDown ilovasini oching va shu kodni kiriting.
  Agar ilova bo'lmasa: https://f0521.55fh.xyz/app/
  ```
- `/code` ni `COMMANDS` ro'yxatiga qo'shish (`app.py`): `BotCommand(command='code', description='Ilovaga kirish kodi')`.
- Majburiy kirish funnel'i uchun: `/start` va `/me` javoblariga "📲 Ilova kodi" inline tugmasini ham qo'shish (ixtiyoriy, lekin tavsiya).
- `is_banned` foydalanuvchiga kod berilmaydi.

---

## 6. ILOVA — Android/Compose

Katalog: `nexusdown app/src/main/kotlin/uz/nexusdown/`. `build.gradle`: `versionCode 9`, `versionName '1.6'`. "About" matni `Native v1.6`.

### 6.1 Auth holati va saqlash
- Yangi `Auth.kt` (yoki `NexusApp` ichida): `SharedPreferences` yoki DataStore'da saqlanadi:
  - `token: String?`
  - `deviceId: String` — birinchi ochilishda `UUID.randomUUID().toString()`, keyin o'zgarmaydi.
  - `premium: Boolean` (keshlangan), `premiumExpiresAt` (ixtiyoriy).
  - `name: String?`
- Baza URL: `https://f0521.55fh.xyz` (konstanta; `latest.json` bilan bir xil host).

### 6.2 Kirish gate'i (majburiy)
Ilova ochilganda:
1. `token == null` → **LoginScreen**.
2. `token != null` → `POST /api/app/status {token}`:
   - **200 valid=true** → `premium` ni javobdan yangilab, asosiy ekran.
   - **401 valid=false** → tokenni o'chir, LoginScreen.
   - **Tarmoq xatosi** (internet yo'q/timeout) → tokenni O'CHIRMA; keshlangan `premium` bilan ichkariga kirgiz (foydalanuvchini bloklamaslik). Faqat aniq 401 da logout.

### 6.3 LoginScreen (Compose)
- Sarlavha: "Telegram orqali kirish".
- Matn: "@nexusdownbot ga o'ting, /code buyrug'i bilan kod oling va shu yerga kiriting."
- Tugma **"Botni ochish"** → `Intent(ACTION_VIEW, "https://t.me/nexusdownbot")`.
- 6 xonali kod maydoni (raqamli klaviatura).
- Tugma **"Kirish"** → `POST /api/app/redeem {code, deviceId, app_version}`:
  - 200 → `token`, `premium`, `name` saqlanadi → asosiy ekran.
  - 400 → xato matni: `invalid_code`→"Kod noto'g'ri", `expired_code`→"Kod muddati o'tgan, yangisini oling", `too_many_attempts`→"Juda ko'p urinish, yangi kod oling".
- Progress va xato holatlari ko'rsatilsin.

### 6.4 Premium'ni ulash
- Hozirgi placeholder `premium` (NexusApp) o'rniga saqlangan/sinxronlangan qiymat ishlatilsin.
- `Ads.kt` dagi `gate(...)`: `premium == true` → reklama ko'rsatilmaydi, to'g'ridan-to'g'ri davom. `premium == false` → hozirgidek interstitial.
- Premium ochilishda `/status` orqali yangilanadi (admin bergач keyingi ochilishda kuchga kiradi).

### 6.5 Chiqish (logout)
- Asosiy ekran menyusiga (yoki "About"/sozlamalar panelига) **"Chiqish"** qo'shilsin.
- Bosilganda: `POST /api/app/logout {token}` (xato bo'lsa ham davom), token/premium/name o'chiriladi → LoginScreen.

### 6.6 Tarmoq
- Kичкина HTTP klient (mavjud `java.net.HttpURLConnection` pattern — `Engine.downloadToFile` ga o'xshash) yoki OkHttp. JSON uchun `org.json` yetarli. Timeout 15s. `User-Agent: NexusDown/1.6`.

---

## 7. Chekka holatlar va xavfsizlik

- Kod: 6 xonali, 10 daqiqa, bir martalik, 5 urinishdан keyin bekor. Brute-force'ga qarshi: IP yoki device_id bo'yicha daqiqada N redeem (ixtiyoriy rate-limit).
- Token: `secrets.token_hex(32)` — taxmin qilib bo'lmaydi; parol yo'q.
- 1 akkaunt = 1 qurilma: `AppDevice.bind` eski tokenlarni `active=False` qiladi → eski qurilma keyingi `/status` da 401 oladi va chiqadi.
- Qayta o'rnatish (reinstall): `device_id` yangi bo'ladi → yangi kod kerak (normal).
- Admin har doim premium (`is_premium_active` admin'ni true qaytaradi).
- Premium muddati o'tsa `is_premium_active` false → keyingi `/status` reklama qaytaradi.
- `is_banned` foydalanuvchi: `/redeem` 400 `banned` qaytarsin, bot kod bermasin.

## 8. Deploy

- Server: `git pull` → `python manage.py migrate` → Passenger'ni qayta ishga tushirish (`passenger_wsgi.py` touch) + botni qayta ishga tushirish (`runbot`).
- `config/urls.py` dagi `api/app/` `.htaccess` bilan to'qnashmasligi kerak — hozirgi `RewriteRule ^app/` faqat `/app/` (APK) uchun; `/api/app/` boshqa yo'l, Passenger'ga o'tadi. Tekshirish kerak.
- Ilova: v1.6 build (`assembleRelease`, **o'sha imzo kaliti** `.signing/`), 4 ABI APK + `latest.json` (versionCode 9) serverga.

## 9. Qabul mezonlari (test checklist)

1. Botда `/code` → 6 xonali kod; "🔄 Yangilash" yangi kod beradi, eskisi ishlamaydi.
2. Ilova birinchi ochilishda LoginScreen; noto'g'ri kod → xato; to'g'ri kod → ichkari.
3. Admin premium beradi → ilovani qayta ochish → reklamasiz; premiumни olib tashlasa → reklama qaytadi.
4. Bitta akkaunt bilan 2-qurilmada kirish → 1-qurilma keyingi ochilishda chiqib ketadi.
5. "Chiqish" → LoginScreen; token bekor.
6. Internet yo'qligida ochilish → keshlangan holat bilan ishlaydi (bloklamaydi); 401 da chiqaradi.
7. Yuklab olish (YouTube/Instagram) avvalgidek telefonда ishlaydi.
