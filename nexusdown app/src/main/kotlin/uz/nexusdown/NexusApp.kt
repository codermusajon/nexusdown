package uz.nexusdown

import android.app.*
import android.content.Context
import android.content.Intent
import android.net.*
import android.os.IBinder
import com.google.android.gms.ads.MobileAds
import com.yausername.youtubedl_android.YoutubeDL
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.*
import java.io.File
import java.util.UUID

data class Task(val text:String,val percent:Float=-1f)
private typealias Operation = suspend (String)->String

class NexusApp: Application(){
    val scope=CoroutineScope(SupervisorJob()+Dispatchers.IO)
    val engine by lazy { Engine(this) }
    val storage by lazy { Storage(this) }
    val appUpdate by lazy { AppUpdate(this) }
    val ads by lazy { Ads() }
    val auth by lazy { Auth(this,scope) {
        scope.launch(Dispatchers.Main.immediate) {
            cancel()
            result.value=null
            message.value=""
        }
    } }
    val premium: Boolean get() = auth.state.value.account?.active()==true
    private var adsStarted=false
    fun prepareAds(){
        if(adsStarted || premium)return
        adsStarted=true
        MobileAds.initialize(this) {
            scope.launch(Dispatchers.Main.immediate) {
                if(!premium && auth.state.value.account!=null)ads.preload(this@NexusApp)
            }
        }
    }
    val progress=MutableStateFlow<Task?>(null)
    val result=MutableStateFlow<Media?>(null)
    val message=MutableStateFlow("")
    private var pending:Operation?=null
    @Volatile private var operation:Job?=null
    @Volatile private var processId=""
    private var deferredCheck=false
    override fun onCreate(){
        super.onCreate()
        scope.launch { engine.checkUpdate(false) }
        appUpdate.start()
        val cm=getSystemService(ConnectivityManager::class.java)
        cm.registerDefaultNetworkCallback(object:ConnectivityManager.NetworkCallback(){
            override fun onCapabilitiesChanged(network:Network, capabilities:NetworkCapabilities){
                val state=engine.state.value
                if(!state.policy.automatic)return
                val valid=capabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                val wifi=capabilities.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)
                if(!state.policy.allowed(false,valid,wifi))deferredCheck=true
                else if(deferredCheck || (!state.checking && state.message in listOf(
                        "Internet yo‘q. Joriy versiya ishlatiladi.","Yangilash uchun Wi-Fi kerak."))){
                    deferredCheck=false
                    scope.launch { engine.checkUpdate(false) }
                }
            }
            override fun onLost(network:Network){deferredCheck=true}
        })
    }
    fun update(manual:Boolean=true){
        scope.launch { engine.checkUpdate(manual) }
    }
    fun checkApp(){ scope.launch { appUpdate.checkForUpdate(true) } }
    fun downloadApp(){ scope.launch { appUpdate.download() } }
    fun preferences(policy:Policy){
        val old=engine.state.value.policy
        engine.settings(policy)
        if(policy.automatic && (old.nightly!=policy.nightly || !old.automatic || !policy.wifiOnly)) update(false)
    }
    fun inspect(text:String){
        val url=extractLink(text)
        if(url==null){message.value="To‘g‘ri havola kiriting.";return}
        result.value=null
        submit("Formatlar qidirilmoqda",false){id->
            val info=engine.inspect(url,id)
            currentCoroutineContext().ensureActive()
            result.value=info
            ""
        }
    }
    fun download(item:Media,format:Format,subtitles:Boolean){
        submit("Yuklash boshlanmoqda",true){id->
            val dir=File(cacheDir,"media-$id")
            check(dir.mkdirs()){"Vaqtinchalik papka yaratilmadi."}
            try{
                val file=engine.download(item,format,dir,id,subtitles){p,label->progress.value=Task(label,p)}
                currentCoroutineContext().ensureActive()
                progress.value=Task("Telefonga saqlanmoqda")
                storage.saveMedia(item,format,file)
                "Download/NexusDown papkasiga saqlandi."
            }finally{dir.deleteRecursively()}
        }
    }
    fun downloadAll(item:Media){
        submit("Yuklash boshlanmoqda",true){id->
            val dir=File(cacheDir,"media-$id")
            check(dir.mkdirs()){"Vaqtinchalik papka yaratilmadi."}
            try{
                val files=engine.downloadGallery(item,dir,id){p,label->progress.value=Task(label,p)}
                currentCoroutineContext().ensureActive()
                progress.value=Task("Telefonga saqlanmoqda")
                storage.saveGallery(item,files)
                "${files.size} ta fayl Download/NexusDown papkasiga saqlandi."
            }finally{dir.deleteRecursively()}
        }
    }
    fun convert(images:List<Uri>,format:Output,quality:Int){
        submit("Tayyorlanmoqda",true){
            storage.convert(images,format,quality){i->
                progress.value=Task("Rasm ${i+1} / ${images.size}",100f*i/images.size)
            }
            "${format.name} • Download/NexusDown papkasiga saqlandi."
        }
    }
    private fun submit(label:String,longRunning:Boolean,block:Operation){
        if(auth.state.value.account==null || !progress.compareAndSet(null,Task(label)))return
        pending=block
        if(!longRunning){runPending{};return}
        try{startForegroundService(Intent(this,TransferService::class.java))}
        catch(e:Exception){pending=null;progress.value=null;message.value="Yuklashni qayta boshlang."}
    }
    internal fun runPending(done:()->Unit){
        val block=pending ?:return done()
        pending=null
        val id=UUID.randomUUID().toString()
        processId=id
        val job=scope.launch(start=CoroutineStart.LAZY){
            try{
                val text=block(id)
                if(text.isNotEmpty())message.value=text
            }catch(e:Exception){
                message.value=when{
                    !isActive || e is YoutubeDL.CanceledException || e is CancellationException -> "Bekor qilindi."
                    e is SecurityException -> "Faylga ruxsat yo‘q. Rasmlarni qayta tanlang."
                    e is com.yausername.youtubedl_android.YoutubeDLException -> reason(e.message.orEmpty())
                    e is IllegalArgumentException || e is IllegalStateException -> e.message ?: "Amal bajarilmadi."
                    else -> "Faylni qayta ishlab bo‘lmadi. Format va bo‘sh joyni tekshiring."
                }
            }
        }
        operation=job
        job.invokeOnCompletion{
            scope.launch(Dispatchers.Main.immediate){
                operation=null
                processId=""
                progress.value=null
                done()
            }
        }
        job.start()
    }
    fun cancel(){
        pending=null
        val id=processId
        operation?.cancel()
        if(id.isNotBlank())scope.launch {YoutubeDL.destroyProcessById(id)}
        else progress.value=null
    }
    private fun reason(log:String):String=when{
        "Unsupported URL" in log -> "Bu havola qo‘llab-quvvatlanmaydi."
        "Sign in" in log || "login" in log -> "Platforma kirishni yoki tasdiqlashni talab qilyapti."
        "video is unavailable" in log.lowercase() -> "Bu video hozir ochilmaydi. Boshqa havola kiriting."
        "private video" in log.lowercase() -> "Bu video yopiq."
        "not available" in log -> "Format mavjud emas. Havolani qayta tekshiring."
        "No space" in log -> "Telefonda bo‘sh joy yetarli emas."
        "network" in log.lowercase() || "timed out" in log -> "Internetga ulanishni tekshiring."
        else -> "Amal bajarilmadi. Boshqa format tanlang yoki yt-dlp’ni yangilang."
    }
}

class TransferService:Service(){
    override fun onBind(intent:Intent):IBinder?=null
    override fun onStartCommand(intent:Intent?,flags:Int,startId:Int):Int{
        val app=application as NexusApp
        val manager=getSystemService(NotificationManager::class.java)
        val channel="transfers"
        manager.createNotificationChannel(NotificationChannel(channel,"Yuklashlar",NotificationManager.IMPORTANCE_LOW))
        val open=PendingIntent.getActivity(this,0,Intent(this,MainActivity::class.java),PendingIntent.FLAG_IMMUTABLE)
        val notification=Notification.Builder(this,channel).setSmallIcon(android.R.drawable.stat_sys_download)
            .setContentTitle("NexusDown").setContentText(app.progress.value?.text ?: "Saqlanmoqda")
            .setContentIntent(open).setOngoing(true).build()
        startForeground(8,notification)
        app.runPending { stopForeground(STOP_FOREGROUND_REMOVE);stopSelf(startId) }
        return START_NOT_STICKY
    }
    override fun onTimeout(startId:Int,fgsType:Int){
        (application as NexusApp).cancel()
        stopSelf(startId)
    }
}
