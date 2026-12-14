# NexusDown 1.4 tekshiruv hisoboti

2026-yil 14-dekabr · `uz.nexusdown.mobile` · versionCode 7 · Android 10+

**Xulosa.** Release yig‘iladi, imzolar to‘g‘ri va 9 ta modul sinovi o‘tdi. Android Lint bitta xato topdi. Instagram rasmlarini to‘liq yuklash haqidagi reliz izohini sinov tasdiqlamadi.

## Avval tuzatiladigan joylar

1. **Instagram rasmi va aralash karusel** — [Engine.kt, 147–153 va 187–202](src/main/kotlin/uz/nexusdown/Engine.kt) hamda [Formats.kt, 85–95](src/main/kotlin/uz/nexusdown/Formats.kt). [Modul sinovlari](src/test/kotlin/uz/nexusdown/FormatsTest.kt) rasm uchun allaqachon tayyor `ext=jpg` ma’lumotini beradi. APK ichidagi yt-dlp `2026.12.13.232732` bilan tarmoqsiz sinovda [Instagram ekstraktori](https://github.com/yt-dlp/yt-dlp/blob/master/yt_dlp/extractor/instagram.py) `image_versions2.candidates` qiymatlarini `thumbnails` ichiga yozdi. Bitta rasmda va rasm + video karuselida `No video formats found!` xatosi chiqdi. Alohida video qayta ishlandi. `--ignore-no-formats-error` bilan o‘sha namunada rasm URL manzili `thumbnail` maydonida qaytdi. Rasmga tegishli yozuv uchun alohida yuklash yo‘li, video uchun mavjud yt-dlp yo‘li kerak. Karusel tartibi va saqlangan fayllar soni ham tekshirilsin. Bu tajriba haqiqiy Instagram sessiyasidan foydalanmadi.
2. **APK yangilanishi** — [AppUpdate.kt, 39–42 va 80–97](src/main/kotlin/uz/nexusdown/AppUpdate.kt). O‘rnatish oynasi ochilishidan avval faqat faylning 1 000 000 baytdan kattaligi tekshiriladi. Boshqa ilovaning APK fayli ham shu shartdan o‘tadi. Yuklash manzilini ishonchli HTTPS domenlari bilan cheklash, [PackageManager](https://developer.android.com/reference/android/content/pm/PackageManager#getPackageArchiveInfo(java.lang.String,%20int)) orqali paket nomi, yangi versiya kodi va imzolovchi sertifikatni tekshirish kerak. Mos arxitektura yoki universal variant bo‘lmasa, birinchi tasodifiy APK tanlanmasin. Hozirgi serverdagi tekshirilgan ARM64 fayl mos keldi.
3. **Android Lint** — [MainActivity.kt, 114](src/main/kotlin/uz/nexusdown/MainActivity.kt). `LocalContext.current as android.app.Activity` o‘rniga [`LocalActivity.current`](https://developer.android.com/reference/kotlin/androidx/activity/compose/package-summary#LocalActivity()) ishlatish va Activity bo‘lmagan holatni hisobga olish kerak. [Lint hisoboti](build/reports/lint-results-release.html) 1 xato va 12 ogohlantirish ko‘rsatdi. 8 tasi kutubxona versiyalari, 2 tasi ortiqcha SDK sharti va 2 tasi KTX bo‘yicha.
4. **Reliz fayllari** — [1.4 reliz papkasi](build/outputs/apk/release/) ichida joriy APK’lar bor. Asosiy papkadagi `NexusDown.apk`, `NexusDown-arm64.apk` va `SHA256SUMS.txt` esa 1.0-native versiyasiga tegishli. README ham oldingi versiyani tasvirlaydi.

## Boshqa topilmalar

- [Formats.kt, 101–107](src/main/kotlin/uz/nexusdown/Formats.kt) video va audio uchun beshtadan sifat bilan cheklanadi. Pastroq sifatlar va boshqa kodeklar yashirinadi. Barcha formatlar kerak bo‘lsa, kengaytirish tugmasi qo‘shish mumkin.
- [Screens.kt, 86–94](src/main/kotlin/uz/nexusdown/Screens.kt) subtitrni yoqish yoki o‘chirish imkonini beradi. Til tanlash ro‘yxati yo‘q. Mavjud tillar tekshirilmasdan en, ru va uz so‘raladi. Masalan, faqat nemischa subtitr mavjud bo‘lsa ham tugma chiqadi.
- [Engine.kt, 85–138](src/main/kotlin/uz/nexusdown/Engine.kt) avtomatik va qo‘lda tekshirishni, nightly/stable kanallarini va Wi-Fi shartini saqlagan. Tekshiruv vaqtida ikkala GitHub API manzili HTTP 403 va `X-RateLimit-Remaining=0` qaytardi. Ilovada umumiy internet xabari chiqdi. Limitni alohida ko‘rsatish va keyingi avtomatik urinishni [GitHub tavsiya qilgan `X-RateLimit-Reset` vaqtigacha](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) kechiktirish foydali. Mavjud yt-dlp nusxasi saqlanib qoldi.
- [NexusApp.kt, 36–38](src/main/kotlin/uz/nexusdown/NexusApp.kt) ilova ochilganda yt-dlp, APK yangilanishi va AdMob’ni alohida boshlaydi. Wi-Fi cheklovi faqat yt-dlp uchun. Media yuklash va konvertatsiya kodi Django’ga tayanmaydi.

## Tekshirilgan natijalar

- `gradlew.bat --offline testDebugUnitTest assembleRelease` muvaffaqiyatli tugadi. [9 ta test](build/reports/tests/testDebugUnitTest/index.html) o‘tdi. `lintRelease` yuqoridagi xato sababli o‘tmadi.
- 5 ta mahalliy relizning imzosi `apksigner verify` bilan tasdiqlandi. Barcha variantlarda sertifikat bir xil.
- [Server manifesti](https://f0521.55fh.xyz/app/latest.json) 1.4 versiyasini ko‘rsatdi. To‘rtta APK manzili ham HTTP 200 qaytardi. ARM64 fayli serverdan to‘liq o‘qildi va mahalliy APK bilan SHA-256 qiymati bir xil chiqdi. Qolgan uchta server fayli uchun hajm tekshirildi.
- Android 15 x86_64 emulyatorida universal 1.4 avvalgi 1.0-native ustiga o‘rnatildi. Ilova ochildi, oldingi Room tarixi saqlandi va ilova yangilanishini tekshirish 1.4 joriy versiya ekanini ko‘rsatdi.
- 1.4 da mahalliy DASH namunasidan video va audio alohida yuklandi. Birinchi urinishda yangi fayl chiqmadi. Sababi aniqlanmadi. Ikkinchi urinishda `Download/NexusDown/multi (1).mp4` yaratildi. [Natija](build/proofs/release14.mp4) 1 447 292 bayt. `ffprobe` 360p H.264 video (6,000 s) va AAC audio (6,014 s) borligini tasdiqladi.
- Haqiqiy Android telefonda, jonli Instagram yoki TikTok havolasida va reklama daromadi bo‘yicha tekshirilmagan. Serverga o‘zgarish yuborilmadi.

## Instagram sinovini takrorlash

Quyidagi namuna APK tarkibiga kirgan yt-dlp faylidan foydalanadi. Python 3.12 yoki yangiroq versiyada loyiha papkasidan ishga tushiring. Test internetdan rasm olmaydi. U rasm va video ma’lumotlari format tanloviga qanday yetib kelishini ko‘rsatadi.

```python
import sys
sys.path.insert(0, "src/main/res/raw/ytdlp")
from yt_dlp import YoutubeDL
from yt_dlp.extractor.instagram import InstagramIE

photo = {"pk": "1234567", "media_type": 1, "image_versions2": {
    "candidates": [{"url": "https://example.org/photo.jpg", "width": 1080, "height": 1080}]}}
video = {"pk": "1234568", "media_type": 2, "video_versions": [
    {"url": "https://example.org/video.mp4", "id": "mp4-1", "width": 1080, "height": 1080}]}
mixed = {"pk": "1234569", "carousel_media": [photo, video]}
link = "https://www.instagram.com/p/ABC/"
for ignore in (False, True):
    with YoutubeDL({"skip_download": True, "cachedir": False, "quiet": True,
                    "no_warnings": True, "ignore_no_formats_error": ignore}) as ydl:
        ie = InstagramIE(ydl)
        for name, post in [("rasm", photo), ("karusel", mixed), ("video", video)]:
            info = ie._extract_product(post, get_comments=False)
            info.update(extractor="instagram", extractor_key="Instagram",
                        webpage_url=link, original_url=link)
            try:
                result = ydl.process_ie_result(info, download=False)
                print(ignore, name, [(item.get("ext"), item.get("thumbnail"))
                                     for item in result.get("entries", [result])])
            except Exception as error:
                print(ignore, name, str(error).split("!")[0])
```
