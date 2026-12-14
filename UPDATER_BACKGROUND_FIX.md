# NexusDown — Updater fonда yuklash (DownloadManager) — Codex fix-spec

## Muammo
Ilovani yangilash (APK ~88MB) yuklamasi ilovaning **UI jarayonida** ketadi:
- Ilovadан chiqilса / fonга o'tsа → yuklash **bekor bo'ladi** (xato).
- Yuklash **tugaгач** ham fayl saqlanmaydi/qayta ishlatilmaydi → qaytganда **yana yuklaб olishga** to'g'ri keladi.

## Yechim
Self-updater'ning **APK yuklash qismini** Android `DownloadManager` (tizim xizmati) orqali qilish. Media (video/audio) yuklash **o'zgarmaydi** — faqat ilova-yangilash yuklamasi.

## Talablar

1. **DownloadManager bilan yuklash.** ABI-mos APK URL'ini (`latest.json` dan) `DownloadManager.Request` bilan navbatga qo'yish:
   - `setDestinationInExternalFilesDir(ctx, Environment.DIRECTORY_DOWNLOADS, "NexusDown-v<versionCode>-<abi>.apk")` — ilovaning o'z tashqi papkasi, qo'shimcha ruxsat shart emas.
   - `setMimeType("application/vnd.android.package-archive")`.
   - `setNotificationVisibility(VISIBLE_NOTIFY_COMPLETED)` — progress + tugash bildirishnomasi.
   - `setAllowedOverMetered(!wifiOnly)` va `setAllowedOverRoaming(false)` — mavjud **WiFi-only** sozlamasiga mos (`Policy.wifiOnly`).
   - `setTitle("NexusDown v<versionName>")`, `setDescription("Yangilanish yuklanmoqda")`.
   - Yuklash **tizim tomonidan fonда** boradi; ilova yopilса ham davom etadi.

2. **Holatni saqlash va tiklash.**
   - `enqueue()` qaytarган `downloadId` ni `SharedPreferences`да (yuklanаётган `versionCode` bilan birga) saqlash.
   - Ilova ochилганда: saqlanган `downloadId` bo'lsa, `DownloadManager.query(Query().setFilterById(id))` bilan holatni tiklash:
     - `STATUS_RUNNING/PENDING/PAUSED` → progress ko'rsatish (`COLUMN_BYTES_DOWNLOADED_SO_FAR` / `COLUMN_TOTAL_SIZE_BYTES`), yangi enqueue QILMASLIK.
     - `STATUS_SUCCESSFUL` → fayl tayyor, o'rnatishga o'tish.
     - `STATUS_FAILED` → `COLUMN_REASON` bilan xato, "Qayta urinish".
   - Progress kuzatuvi: `ACTION_DOWNLOAD_COMPLETE` broadcast receiver, va UI ochiq bo'lганда davriy `query` (masalan 1s).

3. **Tugaган faylni qayta ishlatish (idempotent).** Yangi enqueue'дан OLDIN:
   - Shu `versionCode`+`abi` uchun fayl allaqachon bor va **to'liq** (hajmi serverdagi Content-Length bilan mos) bo'lsa → **qayta yuklamay**, to'g'ridan-to'g'ri o'rnatishga o'tish.
   - Saqlanган `downloadId` hali ishlаётган bo'lsa → o'shani kuzatish, yangisini boshlamaslik.

4. **O'rnatish (hozirgi mantiq saqlanadi).** Fayl tayyor bo'lганda `FileProvider` (`${applicationId}.updates`) orqali `Intent(ACTION_VIEW)` / `PackageInstaller` bilan o'rnatish. **Imzo kaliti o'sha** (`.signing/`).

5. **Keshni tozalash.** O'rnatishдан keyin, va yangi versiya chiqганда, eski `NexusDown-v*.apk` fayllarини external files papkasidan o'chirish.

6. **Xato holatlari.** `COLUMN_REASON` (masalan `ERROR_INSUFFICIENT_SPACE`, `PAUSED_WAITING_FOR_WIFI`) ni foydalanuvchiga tushunarli matn bilan ko'rsatish. Internet qisqa uzilса DownloadManager o'zi resume qiladi — qo'lда qayta boshlash shart emas.

## Tegishli fayllar
- Updater: `nexusdown app/src/main/kotlin/uz/nexusdown/AppUpdate.kt` (yoki yangilash yuklamasi qayerда bo'lsa) — URL-stream yuklashni DownloadManager'ga almashtirish.
- `AndroidManifest.xml` — FileProvider (`.updates`) allaqachon bor; DownloadManager qo'shimcha ruxsat talab qilmaydi. `ACTION_DOWNLOAD_COMPLETE` receiverّ'ни ro'yxatdan o'tkazish (runtime registered bo'lса `RECEIVER_NOT_EXPORTED`).
- `build.gradle` — `versionCode` ni oshirish (masalan 10), `versionName '1.7'`; "About" matni.

## Qabul mezonlari (test)
1. Yangilash boshланганда ilovадан **chiqing** → yuklash **fonда davom etadi** (bildirishnomада ko'rinadi), xato bermaydi.
2. Yuklash **tugаб**, ilovани yopib qayting → **qayta yuklamайди**, to'g'ridan-to'g'ri o'rnatishни taklif qiladi.
3. Internet qisqa uzilib ulanса → yuklash o'zi davom etadi (resume).
4. WiFi-only yoqилган bo'lса → mobil internetда yuklash kutadi, WiFi'да davom etadi.
5. O'rnatishдан keyin eski APK kesh fayllari o'chiriladi.
6. O'rnatish ishlaydi (imzo kaliti o'zgармаган).
