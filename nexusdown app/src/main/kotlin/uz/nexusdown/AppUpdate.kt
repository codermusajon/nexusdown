package uz.nexusdown

import android.Manifest
import android.app.DownloadManager as DM
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.os.Build
import android.os.Environment
import android.provider.Settings
import androidx.core.content.ContextCompat
import androidx.core.content.FileProvider
import androidx.core.content.edit
import androidx.core.net.toUri
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

private const val MIME = "application/vnd.android.package-archive"
private const val ID = "downloadId"
private const val CODE = "versionCode"
private const val NONE = -1L

class AppUpdate(private val app: NexusApp) {
    private val manager = app.getSystemService(DM::class.java)
    private val prefs = app.getSharedPreferences("appupdate", Context.MODE_PRIVATE)
    private val lock = Mutex()
    private val info = app.packageManager.getPackageInfo(app.packageName, 0)
    private val installed = info.longVersionCode
    private val screen = MutableStateFlow(AppUpdateState(current = info.versionName.orEmpty()))
    val state = screen.asStateFlow()
    private val directory get() = app.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS)
        ?: throw IOException("External files unavailable")
    private val downloadId get() = prefs.getLong(ID, NONE)

    private val completion = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            val id = intent.getLongExtra(DM.EXTRA_DOWNLOAD_ID, NONE)
            if (intent.action != DM.ACTION_DOWNLOAD_COMPLETE || id < 0 || id != downloadId) return
            val pending = goAsync()
            app.scope.launch {
                try { refresh() } finally { pending.finish() }
            }
        }
    }

    fun start() {
        ContextCompat.registerReceiver(app, completion, IntentFilter(DM.ACTION_DOWNLOAD_COMPLETE),
            ContextCompat.RECEIVER_NOT_EXPORTED)
        app.scope.launch {
            restore()
            checkForUpdate(false)
        }
    }

    // Only the observer follows the activity lifetime. Android owns the transfer.
    suspend fun observe() {
        refresh()
        while (currentCoroutineContext().isActive) {
            delay(1000)
            if (state.value.tracking) refresh()
        }
    }

    private fun remember(rel: Release, id: Long = NONE, wifi: Boolean = false) {
        prefs.edit(commit = true) {
            putInt(CODE, rel.code)
            putString("version", rel.name)
            putString("abi", rel.abi)
            putString("url", rel.url)
            putString("notes", rel.notes)
            putString("sha256", rel.sha256)
            putLong("bytes", rel.bytes)
            putLong(ID, id)
            putBoolean("wifi", wifi)
        }
    }

    private fun remembered(): Release? {
        val code = prefs.getInt(CODE, 0)
        if (code <= 0) return null
        return runCatching {
            Release(code, prefs.getString("version", "").orEmpty(), prefs.getString("abi", "").orEmpty(),
                prefs.getString("url", "").orEmpty(), prefs.getString("notes", "").orEmpty(),
                prefs.getLong("bytes", NONE), prefs.getString("sha256", "").orEmpty())
        }.getOrNull()
    }

    private fun clean(keep: Release?) {
        val old = remembered()
        if (old != null && old.fileName != keep?.fileName) {
            if (downloadId >= 0) manager.remove(downloadId)
            prefs.edit(commit = true) { remove(CODE); remove(ID) }
        }
        directory.listFiles()?.filter { it.isFile && obsoleteApk(it.name, installed, keep) }
            ?.forEach { it.delete() }
        // The pre-1.7 updater used just this file.
        File(app.cacheDir, "update.apk").delete()
        if (keep == null) app.getSystemService(NotificationManager::class.java).cancel(42)
    }

    suspend fun restore() = withContext(Dispatchers.IO) {
        lock.withLock {
            val rel = remembered()?.takeIf { it.code > installed }
            try {
                clean(rel)
                if (rel != null) {
                    screen.value = AppUpdateState(screen.value.current, rel, UpdatePhase.AVAILABLE)
                    inspect(rel)
                }
            } catch (_: Exception) {
                if (rel != null) failed(rel, "Saqlangan yangilanishni tekshirib bo‘lmadi.")
            }
        }
    }

    private fun connection(url: String) = (URL(url).openConnection() as HttpURLConnection).apply {
        connectTimeout = 10000
        readTimeout = 15000
        useCaches = false
        instanceFollowRedirects = false
        setRequestProperty("Accept-Encoding", "identity")
    }

    suspend fun checkForUpdate(manual: Boolean) = withContext(Dispatchers.IO) {
        if (!lock.tryLock()) return@withContext
        try {
            if (manual) screen.update { it.copy(working = true, message = "Tekshirilmoqda…") }
            val conn = connection("$SERVER/app/latest.json")
            val obj = try {
                check(conn.responseCode == 200)
                conn.inputStream.bufferedReader().use { JSONObject(it.readText()) }
            } finally { conn.disconnect() }
            val code = obj.getInt(CODE)
            val existing = remembered()
            // A stale proxy response must not cancel a newer download.
            if (existing != null && existing.code > installed && code < existing.code) {
                inspect(existing)
            } else if (code > installed) {
                val latest = Release.select(obj, Build.SUPPORTED_ABIS.toList())
                if (existing?.fileName != latest.fileName) {
                    clean(latest)
                    remember(latest)
                } else {
                    remember(latest, downloadId, prefs.getBoolean("wifi", false))
                }
                inspect(latest)
                if (prefs.getInt("notified", 0) != code && screen.value.phase == UpdatePhase.AVAILABLE) {
                    notifyUpdate(latest)
                }
            } else {
                clean(null)
                screen.value = AppUpdateState(screen.value.current,
                    message = if (manual) "Eng yangi versiya o‘rnatilgan." else "")
            }
        } catch (_: Exception) {
            if (manual) screen.update { it.copy(message = "Tekshirib bo‘lmadi. Internetni tekshiring.") }
        } finally {
            screen.update { it.copy(working = false) }
            lock.unlock()
        }
    }

    private suspend fun refresh() = withContext(Dispatchers.IO) {
        if (!lock.tryLock()) return@withContext
        try {
            val rel = remembered() ?: return@withContext
            if (rel.code > installed && (downloadId >= 0 || state.value.tracking)) inspect(rel)
        } catch (_: Exception) {
            screen.update { it.copy(message = "Yuklash holatini o‘qib bo‘lmadi. Qayta tekshiriladi.") }
        } finally { lock.unlock() }
    }

    private fun lookup(rel: Release): Transfer? {
        val saved = downloadId
        val query = DM.Query()
        if (saved >= 0) query.setFilterById(saved)
        // Also recover the narrow window between enqueue() and committing the ID.
        val path = File(directory, rel.fileName).absolutePath
        val cursor = manager.query(query) ?: throw IOException("DownloadManager unavailable")
        cursor.use { c ->
            fun number(key: String) = c.getLong(c.getColumnIndexOrThrow(key))
            while (c.moveToNext()) {
                val id = number(DM.COLUMN_ID)
                if (saved < 0) {
                    val local = c.getString(c.getColumnIndexOrThrow(DM.COLUMN_LOCAL_URI))
                    if (local?.toUri()?.path != path) continue
                    remember(rel, id, prefs.getBoolean("wifi", false))
                }
                return Transfer(id, number(DM.COLUMN_STATUS).toInt(), number(DM.COLUMN_REASON).toInt(),
                    number(DM.COLUMN_BYTES_DOWNLOADED_SO_FAR).coerceAtLeast(0), number(DM.COLUMN_TOTAL_SIZE_BYTES))
            }
        }
        return null
    }

    private fun failed(rel: Release, message: String) {
        screen.value = AppUpdateState(screen.value.current, rel, UpdatePhase.FAILED, message)
    }

    private fun tracking(rel: Release, transfer: Transfer) {
        val cm = app.getSystemService(ConnectivityManager::class.java)
        val caps = cm.getNetworkCapabilities(cm.activeNetwork)
        val waitWifi = prefs.getBoolean("wifi", false) &&
            (cm.isActiveNetworkMetered || caps?.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) != true)
        val phase = when (transfer.status) {
            DM.STATUS_PAUSED -> UpdatePhase.PAUSED
            DM.STATUS_RUNNING -> UpdatePhase.RUNNING
            else -> UpdatePhase.QUEUED
        }
        val text = when {
            waitWifi && phase != UpdatePhase.RUNNING -> "Wi-Fi kutilmoqda. Ulanganda yuklash davom etadi."
            phase == UpdatePhase.PAUSED -> transfer.pausedMessage()
            phase == UpdatePhase.RUNNING -> "Yangilanish fonda yuklanmoqda."
            else -> "Yuklash navbatga qo‘shildi."
        }
        screen.value = AppUpdateState(screen.value.current, rel, phase, text, transfer.done,
            transfer.total.takeIf { it > 0 } ?: rel.bytes)
    }

    private fun contentLength(rel: Release): Long {
        val conn = connection(rel.url)
        return try {
            conn.requestMethod = "HEAD"
            check(conn.responseCode == 200)
            conn.contentLengthLong.also { check(it in 1..MAX_APK) }
        } finally { conn.disconnect() }
    }

    private fun verified(file: File, rel: Release, expected: Long): Boolean {
        if (!file.isFile || expected !in 1..MAX_APK || file.length() != expected) return false
        if (rel.sha256.isNotEmpty()) {
            val digest = MessageDigest.getInstance("SHA-256")
            file.inputStream().buffered().use { stream ->
                val buffer = ByteArray(128 * 1024)
                while (true) {
                    val n = stream.read(buffer)
                    if (n < 0) break
                    digest.update(buffer, 0, n)
                }
            }
            if (digest.digest().joinToString("") { "%02x".format(it) } != rel.sha256) return false
        }
        val pm = app.packageManager
        val flags = PackageManager.GET_SIGNING_CERTIFICATES
        val apk = pm.getPackageArchiveInfo(file.absolutePath, flags) ?: return false
        val ours = pm.getPackageInfo(app.packageName, flags).signingInfo?.apkContentsSigners?.toSet()
        return apk.packageName == app.packageName && apk.longVersionCode == rel.code.toLong() &&
            apk.longVersionCode > installed && !ours.isNullOrEmpty() &&
            apk.signingInfo?.apkContentsSigners?.toSet() == ours
    }

    // Always reconcile system state before considering a new request.
    private fun inspect(rel: Release): UpdatePhase {
        val transfer = lookup(rel)
        if (transfer?.active == true) {
            tracking(rel, transfer)
            return state.value.phase
        }
        val file = File(directory, rel.fileName)
        if (file.isFile && file.length() > 0 && transfer?.status != DM.STATUS_FAILED) {
            val expected = rel.bytes.takeIf { it > 0 } ?: transfer?.total?.takeIf { it > 0 } ?: contentLength(rel)
            if (verified(file, rel, expected)) {
                if (rel.bytes <= 0) remember(rel.copy(bytes = expected), downloadId, prefs.getBoolean("wifi", false))
                screen.value = AppUpdateState(screen.value.current, rel, UpdatePhase.READY,
                    "APK tayyor. Uni qayta yuklamasdan o‘rnatishingiz mumkin.")
                return UpdatePhase.READY
            }
        }
        when {
            transfer?.status == DM.STATUS_FAILED -> failed(rel, transfer.failureMessage())
            downloadId >= 0 || file.exists() -> failed(rel, "Fayl to‘liq emas yoki imzosi mos kelmadi.")
            else -> screen.value = AppUpdateState(screen.value.current, rel, UpdatePhase.AVAILABLE)
        }
        return state.value.phase
    }

    suspend fun download() = withContext(Dispatchers.IO) {
        lock.withLock {
            val rel = remembered()?.takeIf { it.code > installed } ?: return@withLock
            try {
                screen.update { it.copy(working = true) }
                if (inspect(rel) == UpdatePhase.READY || screen.value.tracking) return@withLock
                val file = File(directory, rel.fileName)
                val oldId = downloadId
                if (oldId >= 0) manager.remove(oldId)
                if (file.exists() && !file.delete()) throw IOException("Cannot replace incomplete file")
                val wifi = app.engine.state.value.policy.wifiOnly
                val request = DM.Request(rel.url.toUri())
                    .setDestinationInExternalFilesDir(app, Environment.DIRECTORY_DOWNLOADS, rel.fileName)
                    .setMimeType(MIME)
                    .setTitle("NexusDown v${rel.name}")
                    .setDescription("Yangilanish yuklanmoqda")
                    .setNotificationVisibility(DM.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
                    .setAllowedOverMetered(!wifi)
                    .setAllowedOverRoaming(false)
                if (wifi) request.setAllowedNetworkTypes(DM.Request.NETWORK_WIFI)
                remember(rel, NONE, wifi)
                val id = manager.enqueue(request)
                check(id >= 0)
                remember(rel, id, wifi)
                app.getSystemService(NotificationManager::class.java).cancel(42)
                tracking(rel, Transfer(id, DM.STATUS_PENDING, 0, 0, rel.bytes))
            } catch (_: Exception) {
                failed(rel, "Yuklashni boshlash uchun internet va bo‘sh joyni tekshiring.")
            } finally { screen.update { it.copy(working = false) } }
        }
    }

    // Only a foreground activity, after an explicit user action, can open the installer.
    suspend fun install(activity: MainActivity) = withContext(Dispatchers.IO) {
        lock.withLock {
            val rel = remembered() ?: return@withLock
            if (state.value.phase != UpdatePhase.READY) return@withLock
            try {
                screen.update { it.copy(working = true) }
                if (inspect(rel) != UpdatePhase.READY) return@withLock
                val uri = FileProvider.getUriForFile(app, "${app.packageName}.updates", File(directory, rel.fileName))
                withContext(Dispatchers.Main.immediate) installUi@{
                    if (!activity.lifecycle.currentState.isAtLeast(androidx.lifecycle.Lifecycle.State.RESUMED)) {
                        return@installUi
                    }
                    if (!app.packageManager.canRequestPackageInstalls()) {
                        screen.update { it.copy(message = "O‘rnatishga ruxsat bering va «O‘rnatish»ni bosing.") }
                        activity.allowInstaller(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                            "package:${app.packageName}".toUri()))
                    } else {
                        activity.startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri, MIME)
                            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))
                        screen.update { it.copy(message = "O‘rnatishni Android oynasida tasdiqlang.") }
                    }
                }
            } catch (e: CancellationException) {
                throw e
            } catch (_: Exception) {
                screen.update { it.copy(message = "O‘rnatish oynasi ochilmadi. Ruxsatni tekshiring.") }
            } finally { screen.update { it.copy(working = false) } }
        }
    }

    private fun notifyUpdate(rel: Release) {
        if (Build.VERSION.SDK_INT >= 33 && app.checkSelfPermission(
            Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return
        val mgr = app.getSystemService(NotificationManager::class.java)
        mgr.createNotificationChannel(NotificationChannel("updates", "Ilova yangilanishi",
            NotificationManager.IMPORTANCE_DEFAULT))
        val open = PendingIntent.getActivity(app, 0, Intent(app, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE)
        mgr.notify(42, Notification.Builder(app, "updates")
            .setSmallIcon(android.R.drawable.stat_sys_download)
            .setContentTitle("Yangi versiya tayyor")
            .setContentText("NexusDown ${rel.name} — sozlamalardan yuklab oling")
            .setContentIntent(open).setAutoCancel(true).build())
        prefs.edit { putInt("notified", rel.code) }
    }
}

// An update can finish while NexusDown isn't open. Remove only this app's own APK cache.
class UpdateInstalledReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != Intent.ACTION_MY_PACKAGE_REPLACED) return
        val pending = goAsync()
        val app = context.applicationContext as NexusApp
        app.scope.launch {
            try { app.appUpdate.restore() } finally { pending.finish() }
        }
    }
}
