# NexusDown 1.6 sinov hisoboti

2026-yil 14-dekabr • `uz.nexusdown.mobile` • versionCode 9

## Tarqatish

- [Android uchun yuklash](https://f0521.55fh.xyz/app/) sahifasi HTTP 200 qaytardi. Avval shu manzil HTTP 403 qaytarayotgan edi.
- [Manifest](https://f0521.55fh.xyz/app/latest.json) 1.6 va versionCode 9 ko‘rsatdi. ARM64, ARMv7, x86_64 va x86 manzillari HTTP 200 qaytardi. Har biri Android APK turi bilan berildi. Serverdagi fayllarning SHA-256 qiymatlari [mahalliy nusxalarga](release/1.6/SHA256SUMS.txt) mos.
- Universal APK mahalliy papkada qoldi. `apksigner verify` beshta APK’ni tekshirdi. Hammasining sertifikati avvalgi versiyaga mos.
- Server kodi `44251d9` commitidan Git bundle orqali joylandi. GitHub’ga push qilinmadi. Django migratsiyasi `0002_app_login` qo‘llandi. Serverdagi avvalgi ma’lumotlar bazasi va 1.5 APK’lari ommaviy sayt papkasidan tashqarida zaxiralandi. PHP proksi `/api/app/` so‘rovlarini Gunicorn’ga uzatadi. Gunicorn va @nexusdownbot yangilangan kod bilan ishga tushdi.

## Natijalar

| Tekshiruv | Natija |
| --- | --- |
| [Django va bot](build/auth-tests.log) | Mahalliy 38 ta test o‘tdi. Serverda 10 ta kirish testi alohida test bazasida o‘tdi. |
| [Android testlari](build/reports/tests/testDebugUnitTest/index.html) | 12 ta test o‘tdi. |
| [Android Lint](build/reports/lint-results-release.html) | 0 xato, 8 ta kutubxona va Gradle versiyasiga oid ogohlantirish. |
| Telegram | Bot menyusida `/code` borligi Telegram API orqali tasdiqlandi. Kod berish va yangilash avtomatlashtirilgan testdan o‘tdi. |
| [Kirish](preview/login16.png) | Android 15 x86_64 emulyatorida eski ilova ustiga 1.6 o‘rnatildi. Majburiy kirish va jonli serverda yaratilgan kod bilan autentifikatsiya ishladi. |
| [Premium](preview/account16.png) | Tarmoq uzilganida saqlangan Premium holati ko‘rindi. Serverda Premium olib tashlangach qayta ochilganda Bepul maqomi chiqdi. |
| [Seans bekor qilinishi](preview/expired16.png) | HTTPS orqali ikkinchi qurilma sifatida kirilganda eski token 401 oldi. Emulyatordagi sinov seansi serverdan o‘chirilganda ham ilova kirish ekraniga qaytdi. |
| Chiqish | Emulyatorda Chiqish tasdiqlangach serverda sinov hisobining faol qurilmalari soni 0 bo‘ldi. |
| [YouTube formatlari](preview/formats16.png) | [Big Buck Bunny](https://youtu.be/aqz-KE-bpKQ) videosida audio va 480p dan 2160p gacha beshta video sifati chiqdi. |
| [Mahalliy MP3](preview/history16.png) | Premium holatida reklamasiz yuklandi. FFmpeg natijasi 19 039 700 bayt. ffprobe 48 kHz stereo MP3 va 26 442 audio kadrni o‘qidi. |

Vaqtinchalik sinov hisoblari o‘chirildi. Haqiqiy foydalanuvchiga Telegram xabari yuborilmadi. Telegramdagi shaxsiy suhbat, jismoniy ARM telefon, haqiqiy reklama namoyishi va jonli Instagram/TikTok havolalari bilan to‘liq sinov o‘tkazilmadi.

## Xulq-atvor

Kirish kodi 10 daqiqada eskiradi. Uni yangilash oldingisini bekor qiladi. Xato raqam qaysi akkauntga tegishli ekanini aniqlab bo‘lmaydi. Shu sababli 5 xatodan so‘ng shu qurilmaga 10 daqiqalik oynaning qolgan qismida cheklov qo‘yiladi. Alohida IP cheklovi ham bor. Bir nechta foydalanuvchiga bir xil faol kod berilmaydi.

Eski qurilma yoki bloklangan hisob server bilan navbatdagi tekshiruvda chiqadi. Tarmoq bo‘lmasa oxirgi seans ishlaydi. Mahalliy Room tarixi qurilmaga tegishli. Chiqish fayllar va tarixni o‘chirmaydi.
