package uz.nexusdown

import android.content.Intent
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.AccountCircle
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.*
import androidx.core.net.toUri
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter

@Composable
fun LoginScreen(login:LoginState, onLogin:(String)->Unit) {
    var code by remember { mutableStateOf("") }
    var warning by remember { mutableStateOf("") }
    val context=LocalContext.current
    val focus=LocalFocusManager.current
    val ready=code.length==6 && !login.busy
    fun submit(){
        if(ready){
            warning=""
            focus.clearFocus()
            onLogin(code)
        }
    }
    Box(Modifier.fillMaxSize().background(Brush.verticalGradient(
        listOf(raised,background,background))).safeDrawingPadding().imePadding(),
        contentAlignment=Alignment.Center) {
        Column(Modifier.widthIn(max=460.dp).fillMaxWidth().verticalScroll(rememberScrollState())
            .padding(20.dp),verticalArrangement=Arrangement.spacedBy(18.dp)) {
            Row(verticalAlignment=Alignment.CenterVertically){
                Image(painterResource(R.drawable.logo),null,Modifier.size(44.dp))
                Spacer(Modifier.width(10.dp))
                Text("Nexus",fontSize=24.sp,fontWeight=FontWeight.ExtraBold)
                Text("Down",fontSize=24.sp)
            }
            Column(verticalArrangement=Arrangement.spacedBy(9.dp)) {
                Title("Telegram orqali kirish")
                Text("@nexusdownbot ga o‘ting, /code buyrug‘i bilan kod oling va shu yerga kiriting.",
                    color=muted,fontSize=15.sp,lineHeight=22.sp)
            }
            Panel {
                FilledTonalButton(onClick={
                    runCatching {
                        context.startActivity(Intent(Intent.ACTION_VIEW,"https://t.me/nexusdownbot".toUri()))
                    }.onFailure { warning="Telegramda @nexusdownbot ni qidiring." }
                },enabled=!login.busy,shape=RoundedCornerShape(15.dp),
                    modifier=Modifier.fillMaxWidth().heightIn(min=51.dp)){
                    Icon(Icons.AutoMirrored.Filled.Send,null,tint=lilac)
                    Spacer(Modifier.width(10.dp))
                    Text("Botni ochish",fontWeight=FontWeight.Bold,fontSize=16.sp,color=lilac)
                }
                OutlinedTextField(value=code,onValueChange={ value->
                    code=value.filter { it in '0'..'9' }.take(6)
                },singleLine=true,enabled=!login.busy,modifier=Modifier.fillMaxWidth(),
                    label={Text("6 xonali kod")},
                    shape=RoundedCornerShape(15.dp),
                    textStyle=LocalTextStyle.current.copy(fontWeight=FontWeight.Bold,
                        letterSpacing=7.sp,fontSize=24.sp,textAlign=TextAlign.Center),
                    keyboardOptions=KeyboardOptions(keyboardType=KeyboardType.NumberPassword,imeAction=ImeAction.Done),
                    keyboardActions=KeyboardActions(onDone={ submit() }))
                if(login.busy) LinearProgressIndicator(Modifier.fillMaxWidth())
                val error=warning.ifEmpty { login.error }
                if(error.isNotEmpty())Sub(error,color=red)
                Action("Kirish",ready){submit()}
                Sub("Kod bir marta ishlaydi va 10 daqiqa amal qiladi.")
            }
            Sub("Bitta hisob faqat bitta qurilmada ishlaydi. Bu yerda kirsangiz, avvalgi qurilmadagi seans tugaydi.")
        }
    }
}

@Composable
fun AccountPanel(account:Account,logout:()->Unit){
    var confirm by remember { mutableStateOf(false) }
    val premium=account.active()
    Panel {
        Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=space){
            Icon(Icons.Default.AccountCircle,null,tint=lilac,modifier=Modifier.size(36.dp))
            Column(Modifier.weight(1f)){
                Sub("Telegram hisobi")
                Text(account.name,fontSize=17.sp,fontWeight=FontWeight.Bold)
            }
            Text(if(premium)"Premium" else "Bepul",color=if(premium)lime else muted,
                modifier=Modifier.clip(CircleShape).background(raised).padding(horizontal=10.dp,vertical=6.dp),
                fontSize=12.sp,fontWeight=FontWeight.SemiBold)
        }
        if(premium){
            val date=account.expires?.let {
                DateTimeFormatter.ofPattern("dd.MM.yyyy HH:mm").withZone(ZoneId.systemDefault())
                    .format(Instant.parse(it))
            }
            Sub(if(date==null)"Reklamasiz foydalanish muddatsiz." else "Premium $date gacha amal qiladi.")
        }
        if(account.offline)Sub("Serverga ulanib bo‘lmadi. Saqlangan holat ishlatilmoqda.",color=lilac)
        OutlinedButton(onClick={confirm=true},modifier=Modifier.fillMaxWidth()){
            Text("Chiqish",color=red)
        }
    }
    if(confirm)AlertDialog(onDismissRequest={confirm=false},title={Text("Hisobdan chiqasizmi?")},
        text={Text("Yuklangan fayllar va tarix telefonda qoladi. Qayta kirish uchun botdan yangi kod olasiz.")},
        dismissButton={TextButton(onClick={confirm=false}){Text("Bekor qilish")}},
        confirmButton={TextButton(onClick={confirm=false;logout()}){Text("Chiqish",color=red)}})
}
