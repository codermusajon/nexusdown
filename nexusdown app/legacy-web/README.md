# NexusDown 2.0 • Android

[APK](NexusDown.apk) · [Funksiyalar va sinovlar](FUNKSIYALAR.md) · [Bosh ekran](preview/home.png) · [Musiqa](preview/music.png) · [Rasmlar](preview/image.png)

Android 10 va undan yangi qurilmalar uchun mahalliy sinov versiyasi. Ilova Android System WebView orqali APK ichidagi interfeysni ochadi. Android qismi fayl tanlash, ulashish, mikrofon ruxsati va Download/NexusDown papkasiga saqlashni boshqaradi. Internetdan media olish, konvertatsiya, musiqa va hisoblar uchun kompyuterda mobil Django serveri ishlab turishi kerak.

## Ishga tushirish

1. Avvalgi server 8000-portda ishlab turgan bo‘lsa, uning oynasida Ctrl+C bosing.
2. Android telefonda USB debugging’ni yoqing. USB orqali ulang va qurilmada kompyuterga ruxsat bering. Bitta telefon yoki emulyator ulangan bo‘lsin.
3. Windows’da [Start-NexusDown.cmd](Start-NexusDown.cmd) ni ikki marta bosing. Skript APK’ni o‘rnatadi yoki yangilaydi, 8000-portni adb reverse orqali bog‘laydi va mobil serverni ishga tushiradi.
4. Server tayyor bo‘lgach NexusDown’ni oching. Yuqoridagi USB yonidagi yashil nuqta ulanishni bildiradi. Oynani ochiq, kabelni ulangan holda qoldiring. Keyingi ishga tushirishda skriptni yana ochish mumkin.
5. Ilk versiyadagi login sessiyasi o‘rniga yangidan kiring. Hisob yozuvlari mavjud sayt bazasidan olinadi. Telegram uchun avval botda /start va /me ni bosing. Ilovada Hisob → Telegramni ulash bo‘limida ID yoki username va bot orqali kelgan bir martalik kodni kiriting. Bog‘lanish ushbu sessiyada amal qiladi. Chiqishda yoki sessiya tugaganda uni qaytadan tasdiqlash kerak.
6. Ishni tugatgach Ctrl+C bosing va USB debugging’ni o‘chiring.

## Muhim sozlamalar

- Papkani asosiy loyiha ichida qoldiring. Server mavjud .venv, .env, Django modullari, bot modullari hamda SQLite bazasiga tayanadi. Mobil serverni [server/launch.py](server/launch.py) orqali ishga tushirish kerak. Oddiy manage.py runserver yangi /mobile/ yo‘llarini o‘zi yuklamaydi.
- Sayt va bot admin huquqlari alohida. Bot admini bo‘lish uchun BOT_ADMIN_IDS ro‘yxatidagi hisobni Telegram kodi bilan ulang. Administrator o‘zgartirishlari haqiqiy bazaga ta’sir qiladi. Ommaviy xabar tasdiqlangach, botdagi mos foydalanuvchilarga jo‘natiladi.
- Google kirishi telefon brauzerida ochiladi. GOOGLE_CLIENT_ID va Google OAuth mijozida mos JavaScript origin kerak. Mahalliy manzil http://127.0.0.1:8000. Brauzerdagi kodni 2 daqiqada ilovaga kiriting. Email ro‘yxati va tiklash uchun SMTP, Telegram uchun BOT_TOKEN, MP3 va Shazam uchun FFmpeg va tashqi xizmatlarga internet aloqasi zarur.
- Mikrofon faqat ruxsat berilganda ishlaydi. 15 soniyalik yozuv yoki tanlangan fayl serverga yuboriladi. Shazam yo‘li uchun yuklanadigan fayl chegarasi 100 MB. Server aniqlash uchun dastlabki 4 daqiqadan qisqa audio namunalarini oladi.
- Vaqtinchalik havolani olgan har kim serverga ulana olsa faylni olishi mumkin. Mahalliy havola internetda ishlamaydi. Muddati BOT_LINK_HOURS orqali belgilanadi. Server qayta ishga tushsa yoki kesh tozalansa, havola ertaroq bekor bo‘ladi. Ulashiladigan fayllar runtime/files ichida, konvertatsiya natijalari runtime/conversions ichida saqlanadi.
- HTTP faqat mahalliy ulanish uchun. Boshqa serverga o‘tishda mobil API o‘rnatilgan ishonchli HTTPS manzili kerak. Hozirgi ishga tushirish skripti bitta mahalliy jarayonga mo‘ljallangan. Internetga joylash yoki Google Play uchun reliz kaliti bilan imzolash bajarilmagan.

## Dasturchi uchun

PowerShell’da ushbu papkada JDK 17 va Android SDK 36 bilan ishga tushiring.

```powershell
$env:ANDROID_HOME="$env:LOCALAPPDATA\Android\Sdk"
.\gradlew.bat assembleDebug lintDebug
..\.venv\Scripts\python.exe -B tests/test_mobile.py
```

Yig‘ilgan fayl build/outputs/apk/debug/NexusDown-debug.apk ichida bo‘ladi. Skript papka boshidagi NexusDown.apk ni o‘rnatadi.

Interfeys sinovi uchun alohida oynada vaqtinchalik serverni oching. NEXUS_TEST sozlamasi shu PowerShell oynasida qoladi.

```powershell
$env:NEXUS_TEST="1"
..\.venv\Scripts\python.exe -B server/launch.py migrate --noinput
..\.venv\Scripts\python.exe -B server/launch.py runserver 127.0.0.1:8193 --noreload
```

Keyin Playwright, Chromium va Pillow bor ikkinchi oynada `python -B tests/browser.py` buyrug‘ini bajaring. Tugagach sinov serverini Ctrl+C bilan to‘xtating.

Uiverse dizayn namunalari va litsenziyalari [NOTICE](src/main/assets/NOTICE.txt) ichida.
