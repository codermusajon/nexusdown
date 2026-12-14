package uz.nexusdown

import android.app.DownloadManager as DM
import org.json.JSONObject

private val architectures = setOf("arm64-v8a", "armeabi-v7a", "x86", "x86_64", "universal")
private val apkName = Regex("""NexusDown-v([0-9]+)-(arm64-v8a|armeabi-v7a|x86_64|x86|universal)\.apk""")
internal const val MAX_APK = 500_000_000L

data class Release(
    val code: Int, val name: String, val abi: String, val url: String, val notes: String,
    val bytes: Long = -1, val sha256: String = ""
) {
    val fileName get() = "NexusDown-v$code-$abi.apk"

    init {
        require(code > 0 && abi in architectures)
        require(url.startsWith("$SERVER/app/") &&
            url.removePrefix("$SERVER/app/").matches(Regex("""[A-Za-z0-9_./-]+\.apk""")) &&
            ".." !in url)
        require(bytes == -1L || bytes in 1..MAX_APK)
        require(sha256.isEmpty() || sha256.matches(Regex("[a-f0-9]{64}")))
    }

    companion object {
        fun select(data: JSONObject, supported: List<String>): Release {
            val urls = data.getJSONObject("apks")
            val abi = (supported + "universal").first {
                it in architectures && !urls.isNull(it) && urls.getString(it).isNotBlank()
            }
            return Release(data.getInt("versionCode"), data.getString("versionName"), abi,
                urls.getString(abi), data.optString("notes"),
                data.optJSONObject("sizes")?.optLong(abi, -1L) ?: -1L,
                data.optJSONObject("sha256")?.optString(abi).orEmpty())
        }
    }
}

internal fun obsoleteApk(name: String, installed: Long, keep: Release?): Boolean {
    val code = apkName.matchEntire(name)?.groupValues?.get(1)?.toLongOrNull() ?: return false
    return code <= installed || (keep != null && code <= keep.code && name != keep.fileName)
}

enum class UpdatePhase { IDLE, AVAILABLE, QUEUED, RUNNING, PAUSED, READY, FAILED }

data class AppUpdateState(
    val current: String, val available: Release? = null,
    val phase: UpdatePhase = UpdatePhase.IDLE,
    val message: String = "", val downloaded: Long = 0, val total: Long = -1,
    val working: Boolean = false
) {
    val tracking get() = phase == UpdatePhase.QUEUED || phase == UpdatePhase.RUNNING || phase == UpdatePhase.PAUSED
    val progress get() = if (total > 0) (downloaded.toFloat()/total).coerceIn(0f, 1f) else null
}

internal data class Transfer(val id: Long, val status: Int, val reason: Int, val done: Long, val total: Long) {
    val active get() = status == DM.STATUS_PENDING || status == DM.STATUS_RUNNING || status == DM.STATUS_PAUSED
    fun pausedMessage() = when (reason) {
        DM.PAUSED_QUEUED_FOR_WIFI -> "Wi-Fi kutilmoqda. Ulanganda yuklash davom etadi."
        DM.PAUSED_WAITING_FOR_NETWORK -> "Internet kutilmoqda. Ulanish tiklansa, yuklash davom etadi."
        DM.PAUSED_WAITING_TO_RETRY -> "Aloqa uzildi. Android yana urinib ko‘radi."
        else -> "Yuklash vaqtincha to‘xtadi. Android uni davom ettiradi."
    }
    fun failureMessage() = when (reason) {
        DM.ERROR_INSUFFICIENT_SPACE -> "Joy yetarli emas. Xotirani bo‘shatib, qayta urinib ko‘ring."
        DM.ERROR_DEVICE_NOT_FOUND, DM.ERROR_FILE_ERROR -> "Saqlash joyiga yozib bo‘lmadi. Xotirani tekshiring."
        DM.ERROR_FILE_ALREADY_EXISTS -> "Shu nomli fayl bor. Qayta urinishda fayl tekshiriladi."
        DM.ERROR_CANNOT_RESUME -> "Server yuklashni davom ettira olmadi. Qayta urinib ko‘ring."
        DM.ERROR_HTTP_DATA_ERROR, DM.ERROR_UNHANDLED_HTTP_CODE, DM.ERROR_TOO_MANY_REDIRECTS ->
            "Serverdan faylni olishda xato yuz berdi. Qayta urinib ko‘ring."
        404, 410 -> "Bu versiya serverda topilmadi. Yangilanishni tekshiring."
        in 400..599 -> "Server xatosi ($reason). Keyinroq qayta urinib ko‘ring."
        else -> "Yuklash yakunlanmadi ($reason). Qayta urinib ko‘ring."
    }
}
