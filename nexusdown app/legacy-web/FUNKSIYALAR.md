# NexusDown 2.0 • imkoniyatlar

## Media va musiqa

| Funksiya | Qayerda ishlatiladi |
|---|---|
| Havola va sifat | Asosiy ekranga havolani joylash yoki Android orqali ulashish. Server qaytargan format, hajm, muqova, sarlavha va davomiylik ko‘rsatiladi. Premiumga tegishli sifatlar qulflanadi. |
| Ko‘rish va eshitish | Tanlangan formatni server tayyorlaydi. Video pleyer yoki audio pleyerda ijro va vaqtni o‘zgartirish mumkin. Katta videolarda avval serverdagi tayyorlash bosqichini kutish kerak. |
| Asl manba va MP3 | Asl oqimni nusxalash, brauzerda ochish, audio olish va FFmpeg orqali MP3 ga aylantirish. Manba aralash video bo‘lsa, audio alohida M4A fayliga ajratiladi. |
| Galereya | Rasmlarni ko‘rish, bittalab yoki butun albomni olish. Sozlamalarda YouTube’dan boshqa manbalar uchun avtomatik yuklash yoqiladi. |
| Google Drive va Docs | Ochiq faylni olish, hujjat eksport variantini tanlash va imzolangan manba havolasini ochish. |
| Musiqa | Qo‘shiq yoki ijrochi bo‘yicha qidirish, natijani tinglash va MP3 saqlash. |
| Shazam | Mikrofon, audio, video yoki tekshirilgan havoladagi musiqani aniqlash. Ma’lumot qaytsa muqova, ijrochi, albom, yil, janr va tashqi havolalar ko‘rinadi. Qo‘shiqning MP3 varianti YouTube qidiruvidan olinadi. |
| Ulashish | Vaqtinchalik havola yoki tasdiqlangan Telegram chatiga fayl, albom va tarixdagi tayyor hujjatni yuborish. Telegram yuborish limiti bot sozlamalaridan olinadi. |

## Rasmlar va PDF

- Ko‘p rasm tanlash, Android orqali qabul qilish, ko‘rish, yana qo‘shish, alohida olib tashlash va tozalash.
- Chapga yoki o‘ngga burish, hammasini aylantirish, nom bo‘yicha saralash, o‘qlar yoki sudrash orqali tartiblash.
- Umumiy PDF, alohida PDF’lar ZIP arxivda, JPG, PNG va WebP.
- A4, Letter, Legal, asl o‘lcham, yo‘nalish, hoshiya, sifat va sahifa raqamlari.

## Hisoblar va boshqaruv

- Sayt logini, email, Google, ro‘yxatdan o‘tish, kod taymeri va qayta yuborish, parolni ko‘rish, kuchini tekshirish va email havolasi bilan yangilash.
- Mehmon va hisob tarixi, qayta qidirish, manbani ochish, tayyor hujjatni olish, bitta yozuv yoki tarixni tozalash.
- Telegramni kod orqali ulash, bot tarixini ko‘rish, statistika, qidiruv hisobi va Premium muddatini tanlangan hisob bo‘yicha ko‘rsatish. Sayt va bot huquqlari alohida saqlanadi.
- Sayt adminlari uchun foydalanuvchi qidirish, statistika, umumiy tarix, muddatli yoki muddatsiz Premium va bepul limitlar.
- Bot adminlari uchun statistika, ID yoki username orqali boshqarish, Premium berish yoki bekor qilish, bloklash, limit, matn yoki chatdagi xabar ID bo‘yicha ommaviy yuborish va natija hisoboti.
- Bot komandalari mobil ekran va tugmalarga moslangan. Telegram chatidagi /start, tugmalar va foydalanuvchi tanlash oynasi Telegramning o‘zida ishlaydi.

## Tekshiruv

[Server sinovlari](tests/test_mobile.py) vaqtinchalik bazada bajarildi. 7 sinovdan 7 tasi o‘tdi. Ular email kodi va parolni tiklash, rasm formatlari va ZIP, Google kodini bir marta ishlatish, ikki xil admin vakolati, Telegram bog‘lash, Premium, audio va videoni qamrab oladi. MP3 sinovi FFmpeg orqali haqiqiy WAV faylini o‘girdi.

[Interfeys sinovi](tests/browser.py) Chromium’da 320–430 px kengliklarda o‘tdi. Rasmlarni tartiblash, ZIP ichidagi PDF’ni yuklash, tarixni o‘chirish, hisob shakllari, media tanlash, Shazam natijasi va ikkala admin paneli tekshirildi. [Ekranlar](preview/) brauzer sinovidan olingan.

Android Lint xato topmadi. APK v2 imzosi va yig‘ilgan faylning nusxasi tekshirildi. Haqiqiy Android qurilmasi ulanmagan. Tashqi Google, Telegram, Shazam, email va media provayderlari bilan jonli sinov qilinmadi. Ularning javoblari sinovda mahalliy namunalar bilan almashtirildi. Haqiqiy ommaviy xabar yuborilmadi.
