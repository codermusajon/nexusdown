package uz.nexusdown

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.core.content.edit
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import org.json.JSONObject
import java.io.IOException
import java.net.URL
import java.security.KeyStore
import java.time.Instant
import java.util.UUID
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import javax.net.ssl.HttpsURLConnection

const val SERVER = "https://f0521.55fh.xyz"

data class Account(val name:String, val premium:Boolean, val expires:String?, val offline:Boolean=false) {
    fun active(now:Instant=Instant.now()) = premium && (expires == null ||
        runCatching { Instant.parse(expires).isAfter(now) }.getOrDefault(false))
}
data class LoginState(val account:Account?=null, val busy:Boolean=true, val error:String="")
internal data class Reply(val status:Int, val data:JSONObject)

internal fun accountFrom(json:JSONObject):Account {
    val expiry = if(json.isNull("premium_expires_at")) null else json.getString("premium_expires_at")
    return Account(json.getString("name"), json.getBoolean("premium"), expiry)
}

internal fun loginError(error:String) = when(error) {
    "invalid_code" -> "Kod noto‘g‘ri. Olti raqamni tekshiring."
    "expired_code" -> "Kod muddati o‘tgan. Botdan yangi kod oling."
    "too_many_attempts" -> "Urinishlar juda ko‘p. 10 daqiqadan so‘ng yangi kod oling."
    "banned" -> "Bu hisobga kirish cheklangan."
    else -> "Kirish amalga oshmadi. Qayta urinib ko‘ring."
}

private fun post(endpoint:String, body:JSONObject):Reply {
    val conn=URL("$SERVER/api/app/$endpoint").openConnection() as HttpsURLConnection
    try {
        conn.instanceFollowRedirects=false
        conn.requestMethod="POST"
        conn.connectTimeout=15000
        conn.readTimeout=15000
        conn.useCaches=false
        conn.doOutput=true
        conn.setRequestProperty("Content-Type","application/json")
        conn.setRequestProperty("Accept","application/json")
        conn.setRequestProperty("User-Agent","NexusDown/${BuildConfig.VERSION_NAME}")
        conn.outputStream.use { it.write(body.toString().toByteArray()) }
        val status=conn.responseCode
        val stream=if(status>=400)conn.errorStream else conn.inputStream
        val text=stream?.bufferedReader()?.use { it.readText() }.orEmpty()
        if(status==401) return Reply(status,JSONObject())
        if(status!=200 && status!=400) throw IOException("Server unavailable")
        return Reply(status,JSONObject(text))
    } finally { conn.disconnect() }
}

// Keep the opaque token out of the prefs file and Compose's saved state.
private class SessionStore(context:Context) {
    private val prefs=context.getSharedPreferences("app_login",Context.MODE_PRIVATE)
    private val alias="nexusdown.auth.v1"
    val deviceId:String by lazy {
        prefs.getString("device",null) ?: UUID.randomUUID().toString().also {
            prefs.edit(commit=true) { putString("device",it) }
        }
    }
    private fun key():SecretKey {
        val store=KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey(alias,null) as? SecretKey)?.let { return it }
        val generator=KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore")
        generator.init(KeyGenParameterSpec.Builder(alias,
            KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
        return generator.generateKey()
    }
    fun read():JSONObject? {
        val saved=prefs.getString("session",null) ?: return null
        val bytes=Base64.decode(saved,Base64.NO_WRAP)
        val cipher=Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE,key(),GCMParameterSpec(128,bytes,0,12))
        return JSONObject(String(cipher.doFinal(bytes,12,bytes.size-12), Charsets.UTF_8))
    }
    fun save(token:String, account:Account) {
        val value=JSONObject().put("token",token).put("name",account.name)
            .put("premium",account.premium).put("premium_expires_at",account.expires)
        val cipher=Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE,key())
        val bytes=cipher.iv+cipher.doFinal(value.toString().toByteArray())
        prefs.edit(commit=true) { putString("session",Base64.encodeToString(bytes,Base64.NO_WRAP)) }
    }
    fun clear() { prefs.edit(commit=true) { remove("session") } }
}

class Auth(context:Context, private val scope:CoroutineScope, private val signedOut:()->Unit) {
    private val store=SessionStore(context)
    private val lock=Mutex()
    private val current=MutableStateFlow(LoginState())
    val state=current.asStateFlow()
    @Volatile private var token:String?=null

    fun refresh() {
        scope.launch {
            if(!lock.tryLock()) return@launch
            try {
                val local=store.read()
                if(local==null){
                    current.value=LoginState(busy=false)
                    return@launch
                }
                val saved=local.getString("token")
                val cached=accountFrom(local)
                token=saved
                val reply=runCatching { post("status",JSONObject().put("token",saved)) }.getOrNull()
                if(reply?.status==401){
                    forget("Seans tugadi. Botdan yangi kod oling.")
                    return@launch
                }
                val online=reply?.takeIf { it.status==200 && it.data.optBoolean("valid") }
                    ?.let { runCatching { accountFrom(it.data) }.getOrNull() }
                if(online!=null && online!=cached) runCatching { store.save(saved,online) }
                current.value=LoginState(online ?: cached.copy(offline=true),busy=false)
            }catch(e:Exception){
                current.value=LoginState(busy=false,error="Saqlangan seans ochilmadi. Qayta kiring.")
            }finally{ lock.unlock() }
        }
    }

    fun redeem(code:String) {
        if(!code.matches(Regex("[0-9]{6}")) || current.value.busy || current.value.account!=null)return
        current.value=LoginState()
        scope.launch {
            lock.withLock {
                try {
                    val response=post("redeem",JSONObject().put("code",code)
                        .put("device_id",store.deviceId).put("app_version",BuildConfig.VERSION_NAME))
                    if(response.status!=200 || !response.data.optBoolean("ok")){
                        current.value=LoginState(busy=false,error=loginError(response.data.optString("error")))
                        return@withLock
                    }
                    val issued=response.data.getString("token")
                    check(issued.matches(Regex("[a-f0-9]{64}")))
                    val account=accountFrom(response.data)
                    store.save(issued,account)
                    token=issued
                    current.value=LoginState(account,busy=false)
                }catch(e:Exception){
                    current.value=LoginState(busy=false,error=if(e is IOException)
                        "Serverga ulanib bo‘lmadi. Internetni tekshiring."
                        else "Kirish amalga oshmadi. Botdan yangi kod oling.")
                }
            }
        }
    }

    private fun forget(message:String=""){
        token=null
        store.clear()
        signedOut()
        current.value=LoginState(busy=false,error=message)
    }

    fun logout(){
        if(current.value.account==null) return
        current.value=LoginState()
        scope.launch {
            val previous=lock.withLock {
                val active=token
                forget()
                active
            }
            if(previous!=null)runCatching { post("logout",JSONObject().put("token",previous)) }
        }
    }
}
