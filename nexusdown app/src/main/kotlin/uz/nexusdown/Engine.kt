package uz.nexusdown

import android.content.Context
import androidx.core.content.edit
import android.content.ContextWrapper
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import com.yausername.ffmpeg.FFmpeg
import com.yausername.youtubedl_android.YoutubeDL
import com.yausername.youtubedl_android.YoutubeDLRequest
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import org.json.JSONObject
import java.io.File
import java.net.URL
import java.security.MessageDigest
import java.nio.file.Files
import java.nio.file.StandardCopyOption.*

data class EngineState(val policy:Policy, val version:String="…", val checking:Boolean=false,
                       val message:String="", val checkedAt:Long=0)

class Engine(private val context:Context) {
    private val prefs=context.getSharedPreferences("engine",Context.MODE_PRIVATE)
    private val network=context.getSystemService(ConnectivityManager::class.java)
    private val useLock=Mutex()
    private val updateLock=Mutex()
    private val relativePath="${YoutubeDL.baseName}/${YoutubeDL.ytdlpDirName}/${YoutubeDL.ytdlpBin}"
    private val active=File(context.noBackupFilesDir,relativePath)
    private val previous=File(context.noBackupFilesDir,"previous.ytdlp")
    private val staging=object:ContextWrapper(context) {
        override fun getNoBackupFilesDir()=File(context.noBackupFilesDir,"incoming")
        override fun getSharedPreferences(name:String,mode:Int)=context.getSharedPreferences("incoming-$name",mode)
    }
    val state=MutableStateFlow(EngineState(Policy(prefs.getBoolean("nightly",true),
        prefs.getBoolean("auto",true),prefs.getBoolean("wifi",false)),checkedAt=prefs.getLong("checked",0)))

    fun settings(value:Policy){
        prefs.edit {
            putBoolean("nightly",value.nightly)
            putBoolean("auto",value.automatic)
            putBoolean("wifi",value.wifiOnly)
        }
        state.update { it.copy(policy=value,message="",checkedAt=if(it.policy.nightly==value.nightly)it.checkedAt else 0) }
        if(state.value.checkedAt==0L) prefs.edit { remove("checked") }
    }
    private fun caps()=network.getNetworkCapabilities(network.activeNetwork)
    private fun permitted(p:Policy,manual:Boolean):Boolean {
        val net=caps()
        return p.allowed(manual,net?.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)==true,
            net?.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)==true)
    }
    private fun version():String {
        val args=YoutubeDLRequest(emptyList()).addOption("--version")
        return YoutubeDL.execute(args,null,null).out.trim().lineSequence().first().also {
            check(it.matches(Regex("""\d{4}\.\d{2}\.\d{2}(\.\d+)?""")))
        }
    }
    private fun init(){
        // Interrupted swaps always revert to a known working file on the next launch.
        if(previous.exists()) Files.move(previous.toPath(),active.toPath(),ATOMIC_MOVE,REPLACE_EXISTING)
        // The AAR reads this app resource the first time yt-dlp is initialized.
        if(!active.exists())check(context.resources.openRawResource(R.raw.ytdlp).use { it.read() } >= 0)
        YoutubeDL.init(context)
        FFmpeg.init(context)
        if(state.value.version=="…"){
            val v=version()
            state.update { it.copy(version=v) }
        }
    }
    private fun checkDigest(channel: YoutubeDL.UpdateChannel,tag:String,file:File) {
        require(tag.matches(Regex("""\d{4}\.\d{2}\.\d{2}(\.\d+)?""")))
        val connection=URL(channel.apiUrl.substringBeforeLast('/')+"/tags/"+tag).openConnection().apply{
            connectTimeout=10000; readTimeout=15000
        }
        val assets=connection.getInputStream().bufferedReader().use{JSONObject(it.readText())}.getJSONArray("assets")
        val asset=(0 until assets.length()).map { assets.getJSONObject(it) }.first { it.optString("name")=="yt-dlp" }
        require(file.length()==asset.getLong("size") && file.length() in 100000L..30000000L)
        val digest=MessageDigest.getInstance("SHA-256").digest(file.readBytes()).joinToString(""){"%02x".format(it)}
        check(asset.getString("digest")=="sha256:$digest")
    }
    suspend fun checkUpdate(manual:Boolean)=withContext(Dispatchers.IO){
        if(!updateLock.tryLock())return@withContext
        val policy=state.value.policy
        try {
            state.update { it.copy(checking=true,message="yt-dlp tayyorlanmoqda…") }
            useLock.withLock { init() }
            if(!permitted(policy,manual)){
                state.update { it.copy(message=when{
                    !manual && !policy.automatic -> "Avtomatik tekshiruv o‘chiq."
                    policy.wifiOnly -> "Yangilash uchun Wi-Fi kerak."
                    else -> "Internet yo‘q. Joriy versiya ishlatiladi."
                }) }
                return@withContext
            }
            state.update { it.copy(message="${policy.name} tekshirilmoqda…") }
            val channel=if(policy.nightly) YoutubeDL.UpdateChannel.NIGHTLY else YoutubeDL.UpdateChannel.STABLE
            // Library 0.18.1 stores its last tag in dlpVersion. Keep the candidate separate
            // so metadata requests and downloads can continue during the network check.
            staging.getSharedPreferences("youtubedl-android",0).edit {
                putString("dlpVersion",state.value.version)
            }
            val result=YoutubeDL.updateYoutubeDL(staging,channel)
            check(result!=null)
            if(result==YoutubeDL.UpdateStatus.DONE){
                val tag=checkNotNull(YoutubeDL.version(staging))
                val next=File(staging.noBackupFilesDir,relativePath)
                check(permitted(policy,manual))
                checkDigest(channel,tag,next)
                useLock.withLock {
                    check(policy==state.value.policy && permitted(policy,manual))
                    val backup=File(context.noBackupFilesDir,"pending.bak")
                    active.copyTo(backup,overwrite=true)
                    Files.move(backup.toPath(),previous.toPath(),ATOMIC_MOVE,REPLACE_EXISTING)
                    try {
                        Files.move(next.toPath(),active.toPath(),ATOMIC_MOVE,REPLACE_EXISTING)
                        check(version()==tag)
                        check(previous.delete())
                        state.update { it.copy(version=tag) }
                    } catch(e:Exception){
                        Files.move(previous.toPath(),active.toPath(),ATOMIC_MOVE,REPLACE_EXISTING)
                        throw e
                    }
                }
            }
            val now=System.currentTimeMillis()
            prefs.edit { putLong("checked",now) }
            state.update { it.copy(checkedAt=now,message=if(result==YoutubeDL.UpdateStatus.DONE)
                "Yangi versiya o‘rnatildi." else "Eng yangi versiya o‘rnatilgan.") }
        } catch(e:Exception){
            state.update { it.copy(message=if(it.version=="…") "yt-dlp ishga tushmadi. Qayta urinib ko‘ring."
                else "Yangilab bo‘lmadi. Joriy versiya saqlandi. Internetni tekshiring.") }
        } finally {
            state.update { it.copy(checking=false) }
            updateLock.unlock()
        }
    }

    private fun request(url:String)=YoutubeDLRequest(url)
        .addOption("--cache-dir",File(context.cacheDir,"yt-cache").absolutePath)
        .addOption("--no-warnings").addOption("--socket-timeout",20)
        .addOption("--retries",3).addOption("--extractor-retries",2)
    suspend fun inspect(link:String,taskId:String)=useLock.withLock {
        init()
        val args=request(link).addOption("--dump-single-json").addOption("--skip-download")
        // Instagram posts are galleries we want whole; keep image-only entries, which yt-dlp
        // otherwise drops as "No video formats found". Everything else stays single.
        if(isGallerySource(link)) args.addOption("--yes-playlist").addOption("--playlist-end",30)
            .addOption("--ignore-no-formats-error")
        else args.addOption("--no-playlist").addOption("--playlist-end",1)
        currentCoroutineContext().ensureActive()
        val result=YoutubeDL.execute(args,taskId,null)
        parseMedia(link,result.out)
    }
    suspend fun download(media:Media,format:Format,folder:File,taskId:String,subtitles:Boolean,
                         progress:(Float,String)->Unit):File =
        useLock.withLock {
            init()
            val args=request(media.url).addOption("--no-playlist").addOption("--newline").addOption("--no-mtime")
                .addOption("-f",format.selector).addOption("-o",File(folder,"media.%(ext)s").absolutePath)
            if(media.firstEntry) args.addOption("--playlist-items","1")
            if(format.needsAudio) args.addOption("--merge-output-format",if(format.ext=="webm")"webm/mkv" else "mp4/mkv")
            if(format.kind==Kind.MP3)args.addOption("--extract-audio").addOption("--audio-format","mp3")
                .addOption("--audio-quality","0")
            // Only videos can carry subtitles; separate .srt/.vtt files land in the temp
            // folder and are discarded with it, the embedded track rides inside the video.
            if(subtitles && format.kind==Kind.VIDEO) args.addOption("--embed-subs")
                .addOption("--write-subs").addOption("--write-auto-subs").addOption("--sub-langs","en.*,ru.*,uz.*")
            currentCoroutineContext().ensureActive()
            YoutubeDL.execute(args,taskId,false){percent,_,line->
                val label=when{
                    "[Merger]" in line -> "Audio va video birlashtirilmoqda"
                    "[ExtractAudio]" in line -> "MP3 tayyorlanmoqda"
                    "[EmbedSubtitle]" in line || "[SubtitlesConvertor]" in line -> "Subtitrlar joylanmoqda"
                    else -> "Yuklanmoqda"
                }
                progress(percent,label)
            }
            val file=folder.listFiles()?.singleOrNull { it.name.matches(Regex("""media\.[a-zA-Z0-9]{1,8}"""))
                && it.extension !in setOf("part","ytdl","temp") && it.length()>0 }
            checkNotNull(file){"Tayyor fayl topilmadi. Boshqa formatni tanlang."}
            check(format.kind!=Kind.MP3 || file.extension=="mp3"){"MP3 yaratilmadi."}
            file
        }

    // Instagram carousel / photo post. Images come as yt-dlp thumbnails (it exposes no image
    // "format"), so they are fetched directly by URL; any video items go through yt-dlp.
    suspend fun downloadGallery(media:Media,folder:File,taskId:String,
                                progress:(Float,String)->Unit):List<File> =
        useLock.withLock {
            init()
            val g=checkNotNull(media.gallery){"To‘plam emas."}
            val files=ArrayList<File>()
            g.images.forEachIndexed { i,url->
                currentCoroutineContext().ensureActive()
                progress(100f*i/g.count,"Rasm ${i+1}/${g.count}")
                val dst=File(folder,"img_%03d.jpg".format(i+1))
                downloadToFile(url,dst)
                files.add(dst)
            }
            if(g.videoItems.isNotEmpty()){
                currentCoroutineContext().ensureActive()
                progress(-1f,"Video yuklanmoqda")
                val args=request(media.url).addOption("--yes-playlist")
                    .addOption("--playlist-items",g.videoItems.joinToString(","))
                    .addOption("--newline").addOption("--no-mtime").addOption("--merge-output-format","mp4/mkv")
                    .addOption("-o",File(folder,"vid_%(autonumber)03d.%(ext)s").absolutePath)
                YoutubeDL.execute(args,taskId,false){percent,_,_->progress(percent,"Video yuklanmoqda")}
                folder.listFiles()?.filter { it.name.startsWith("vid_") && it.length()>0 }
                    ?.sortedBy { it.name }?.let { files.addAll(it) }
            }
            check(files.isNotEmpty()){"Fayllar yuklanmadi."}
            files
        }

    private fun downloadToFile(url:String,dst:File){
        val conn=URL(url).openConnection().apply{
            connectTimeout=15000; readTimeout=30000
            setRequestProperty("User-Agent","Mozilla/5.0 (Linux; Android 10)")
        }
        conn.getInputStream().use { input-> dst.outputStream().use { input.copyTo(it) } }
        check(dst.length()>0){"Rasm yuklanmadi."}
    }
}
