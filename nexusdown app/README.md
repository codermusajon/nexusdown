# NexusDown Native v1.7

O‘zbekcha, Android 10 va undan keyingi tizimlar uchun Kotlin va Jetpack Compose ilovasi. Videoni olish, audio va videoni FFmpeg bilan birlashtirish, MP3 tayyorlash, rasm konvertatsiyasi va Room tarixi qurilmaning o‘zida ishlaydi. Birinchi kirish Telegram orqali amalga oshiriladi. Django seans va Premium holatini tekshiradi. Video va rasmlarni serverda qayta ishlash talab qilinmaydi.

## O‘rnatish

[Telefon uchun yuklash sahifasi](https://f0521.55fh.xyz/app/) · [1.7 reliz fayllari](release/1.7/) · [Sinovlar](TEKSHIRUV-1.7.md)

- [NexusDown-arm64.apk](NexusDown-arm64.apk) zamonaviy ARM64 telefonlar uchun kichikroq paket.
- [NexusDown.apk](NexusDown.apk) universal paket. ARM64, ARMv7, x86 va x86_64 arxitekturalarini o‘z ichiga oladi. Qurilma turi noma’lum bo‘lsa, shuni tanlang.

Ikkala paket bir xil imzo va bir xil ilova identifikatoriga ega. Bittasini o‘rnatish kifoya. Avvalgi WebView versiyasi alohida ishlaydi. Bu versiyaga uning akkaunti yoki server tarixi ko‘chmaydi. Avvalgi manbalar va APK [legacy-web](legacy-web/) ichida saqlanadi. Gradle bu papkani yangi APK tarkibiga kiritmaydi.

## Ilovani yangilash

1. **Sozlamalar → Ilova yangilanishi** bo‘limida versiyani tekshiring va **Yangilanishni yuklash** tugmasini bosing. Yangilanish fayli qurilmangiz arxitekturasiga qarab tanlanadi.
2. Yuklashni Android DownloadManager bajaradi. Asosiy ekranga qaytishingiz yoki ilovani yopishingiz mumkin. Android yuklash holatini bildirishnomada ko‘rsatadi. Aloqa uzilganda Android qayta urinish vaqtini belgilaydi.
3. **Faqat Wi-Fi’da** yoqilgan bo‘lsa, APK cheklovsiz Wi-Fi ulanishini kutadi. Tanlov yuklash navbatga qo‘shilgan vaqtda olinadi. Roumingda APK yuklanmaydi. Video va audio uchun oldingi sozlamalar saqlangan.
4. Ilovani qayta ochganingizda tugamagan yuklashning holati tiklanadi. Fayl tayyor bo‘lsa, **O‘rnatish** tugmasini bosing. Android ruxsat so‘rasa, NexusDown uchun o‘rnatishga ruxsat bering. **Keyinroq** ni tanlasangiz ham APK saqlanadi. Xato bo‘lsa, sababini o‘qib, **Qayta urinish** ni bosing.
5. Yangi versiya o‘rnatilgach yoki undan yangiroq nashr topilgach, eski o‘rnatish fayllari tozalanadi. Telefonning umumiy Download/NexusDown papkasidagi media fayllari saqlanadi.

1.6 dan 1.7 ga o‘tish avvalgi yangilash mexanizmi orqali bajariladi. Uni qo‘lda o‘rnatish ham mumkin. 1.7 o‘rnatilgach, keyingi yangilanishlar fonda yuklanadi.

## Telegram hisobiga kirish

1. [@nexusdownbot](https://t.me/nexusdownbot) bilan shaxsiy suhbatni oching. **Ilova kodi** tugmasini bosing yoki `/code` yuboring.
2. Ilovaga 6 xonali kodni kiriting. Kod bir marta va 10 daqiqa davomida ishlaydi. Yangisini olish eski kodni bekor qiladi. Uni hech kimga bermang.
3. **Sozlamalar** ekranida hisob, Premium holati va muddati ko‘rinadi. Admin Premium berganda yoki olib tashlaganda ilovani qayta oching. Premium faol bo‘lsa yuklashdan oldin reklama ko‘rsatilmaydi.
4. Boshqa qurilmada yangi kod bilan kirsangiz, avvalgi seans bekor qilinadi. Avvalgi qurilma server bilan keyingi tekshiruvda kirish ekraniga qaytadi. Tarmoq bo‘lmasa, avval kirilgan hisobning saqlangan holati ishlatiladi. Ma’lum Premium muddati o‘tsa, ilova internetsiz ham bepul rejimga o‘tadi.
5. **Sozlamalar → Chiqish** mahalliy seansni o‘chiradi. Tarmoq bor bo‘lsa, serverdagi token ham bekor qilinadi. Yuklangan fayllar va mahalliy Room tarixi telefonda qoladi. Qurilmani boshqa odamga berishdan oldin tarixni alohida tozalang.

[Ilovaga kirish oynasi](preview/login16.png) · [Premium hisob namunasi](preview/account16.png)

## Foydalanish

1. Havolani Asosiy ekranga qo‘ying yoki Android ilovasidan **Ulashish → NexusDown** ni tanlang. Formatlarni topish tugmasini bosing. Birinchi ochilishda Python va FFmpeg tayyorlanishi, YouTube formatlarini topishda esa QuickJS ishlashi vaqt olishi mumkin.
2. Video yoki Audio va MP3 bo‘limidan kerakli qatorni tanlang. Ovozsiz video uchun mos ovoz yo‘li avtomatik olinadi. Tanlangan sifat saqlanadi. Tayyor fayl telefonning **Download/NexusDown** papkasiga yoziladi. Yuklash davomida bildirishnoma xizmati ishlaydi. Bir vaqtning o‘zida bitta amal bajariladi.
3. **Rasmlar** bo‘limida bir yoki bir nechta rasm tanlang. PDF rejimida sahifalar bitta A4 hujjatga yig‘iladi. JPG, PNG va WebP har bir rasm uchun alohida saqlanadi. Xotira sarfini cheklash uchun rasm fayli uzun tomoni 4096 pikselgacha, PDF sahifasi uchun esa 2200 pikselgacha dekodlanadi.
4. **Tarix** bo‘limida faylni oching yoki menyudan ulashing. Tarixdan o‘chirish Downloads ichidagi faylni o‘chirmaydi. Ilova o‘chirilsa, Room bazasi va sozlamalar yo‘qoladi.

## yt-dlp

- APK ichidagi boshlang‘ich nusxa nightly 2026.12.13.232732. Uning SHA-256 qiymati [NOTICE](src/main/assets/licenses/NOTICE.txt) ichida.
- Avtomatik tekshiruv standart holatda yoqilgan. Ilova jarayoni ishga tushganda tanlangan kanal tekshiriladi. Wi-Fi cheklovi dastlab o‘chiq. Uni yoqsangiz, qo‘lda va avtomatik tekshiruv faqat Wi-Fi ulanganda boshlanadi. Bu sozlama videoning o‘zini yuklashga taalluqli emas.
- **Sozlamalar** ekranida joriy versiya, oxirgi muvaffaqiyatli tekshiruv va natija ko‘rinadi. Nightly yoki stable kanalini tanlash mumkin. Avtomatik tekshiruv o‘chiq bo‘lsa, yangi kanalga o‘tish uchun **yt-dlp'ni yangilash** tugmasini bosing.
- youtubedl-android kutubxonasining updateYoutubeDL funksiyasi yangi faylni alohida joyga yuklaydi. Ilova GitHub relizidagi hajm va SHA-256 bilan tekshiradi. Almashtirish boshqa yt-dlp ishi tugagach bajariladi. Yangi nusxaning --version tekshiruvi muvaffaqiyatsiz bo‘lsa avvalgi nusxa tiklanadi.
- Yangilanish faqat yt-dlp uchun. Python, QuickJS va FFmpeg’ni almashtirish APK yangilanishini talab qiladi. Ayrim havolalarda platformaning hududiy, akkaunt yoki mavjudlik talablari bo‘lishi mumkin. V1 ochiq havolalar uchun. Instagram to‘plami uchun 30 tagacha element tekshiriladi. Boshqa to‘plamlarda birinchi element ishlanadi.

## Tuzilishi

- [APK yuklash va o‘rnatish](src/main/kotlin/uz/nexusdown/AppUpdate.kt)
- [Versiya, fayl va yuklash holatlari](src/main/kotlin/uz/nexusdown/UpdatePlan.kt)
- [Yangilash sinovlari](src/test/kotlin/uz/nexusdown/UpdatePlanTest.kt)

- [Kirish va shifrlangan seans](src/main/kotlin/uz/nexusdown/Auth.kt)
- [Kirish va chiqish ekranlari](src/main/kotlin/uz/nexusdown/LoginScreen.kt)
- [Django API](../telegram_bot/api.py) va [bot buyruqlari](../telegram_bot/bot/handlers/account.py)
- [Android kirish sinovlari](src/test/kotlin/uz/nexusdown/AuthTest.kt) va [server sinovlari](../telegram_bot/test_app_login.py)

- [Interfeys va Android ulashish](src/main/kotlin/uz/nexusdown/MainActivity.kt)
- [Formatlar va sifatlar](src/main/kotlin/uz/nexusdown/Formats.kt)
- [Yangilash va yuklash](src/main/kotlin/uz/nexusdown/Engine.kt)
- [Ilova va foreground service](src/main/kotlin/uz/nexusdown/NexusApp.kt)
- [Room, MediaStore va rasm konvertori](src/main/kotlin/uz/nexusdown/Storage.kt)
- [Natijalar va sozlamalar](src/main/kotlin/uz/nexusdown/Screens.kt)
- [Modul sinovlari](src/test/kotlin/uz/nexusdown/FormatsTest.kt)

## Qayta yig‘ish

JDK 17, Android SDK 36 va Gradle wrapper ishlatiladi. PowerShell’da shu papkadan bajaring.

```powershell
$env:ANDROID_HOME="$env:LOCALAPPDATA\Android\Sdk"
.\gradlew.bat testDebugUnitTest lintRelease assembleRelease
Copy-Item build/outputs/apk/release/NexusDown-universal-release.apk NexusDown.apk -Force
Copy-Item build/outputs/apk/release/NexusDown-arm64-v8a-release.apk NexusDown-arm64.apk -Force
```

Release imzosi uchun maxfiy kalit va parol mahalliy .signing papkasida alohida saqlanadi. Ikkalasini birgalikda xavfsiz zaxiralang. Manba papkasini boshqalarga yuborishda .signing ni chiqarib tashlang. U Git va APK tarkibiga qo‘shilmaydi. Kelgusi APK yangilanishlari ayni kalit bilan imzolanishi kerak.

## Server bilan bog‘lanish

`POST /api/app/redeem`, `POST /api/app/status` va `POST /api/app/logout` JSON orqali ishlaydi. Kod va token server bazasida HMAC qiymati sifatida saqlanadi. Qurilmadagi seans Android Keystore kaliti bilan shifrlanadi. Koddagi xatolar noma’lum hisobga bog‘lab bo‘lmagani uchun noto‘g‘ri urinishlar qurilma bo‘yicha ham sanaladi. 5 marta xato kiritilganda qurilmada 10 daqiqalik oynaning qolgan qismi uchun cheklov ishlaydi. Bir IP manziliga bir daqiqada 30 ta noto‘g‘ri urinish chegarasi bor.

Hostingda HTTPS so‘rovlar PHP proksi orqali Gunicorn jarayoniga yo‘naltiriladi. `/app/` statik tarqatish papkasi va `/api/app/` Django yo‘li alohida. Chiqarishdan oldin [manifest](release/1.7/latest.json) va [nazorat qiymatlari](release/1.7/SHA256SUMS.txt) bilan to‘rtta APK’ni tekshiring. Serverga `.signing` katalogini yubormang.

## Manbalar

[Seal](https://github.com/JunkFood02/Seal) loyihasining ishga tushirish, vazifalar va yangilanish yondashuvi o‘rganildi. Seal kodi ko‘chirilmagan. Ilova [youtubedl-android](https://github.com/yausername/youtubedl-android) kutubxonasi va FFmpeg artefaktini Maven Central’dan oladi. Kutubxonaning [GPL-3.0 litsenziyasi](src/main/assets/licenses/youtubedl-android.txt) APK ichida ham berilgan.
