package uz.nexusdown

import android.content.ClipboardManager
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.*
import androidx.compose.foundation.shape.*
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material.icons.automirrored.filled.List
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.*
import androidx.compose.ui.graphics.*
import androidx.compose.ui.graphics.drawscope.*
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.*
import androidx.compose.ui.unit.*
import androidx.core.content.IntentCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import kotlinx.coroutines.launch

val background=Color(0xFF0D0F18)
val surface=Color(0xFF1A1D2D)
val raised=Color(0xFF272B3F)
val lime=Color(0xFFB7FA76)
val lilac=Color(0xFFC1A9FF)
val muted=Color(0xFFABB0C7)
val white=Color(0xFFF7F7FF)
val red=Color(0xFFFFA2B0)
val space=Arrangement.spacedBy(12.dp)
val corners=RoundedCornerShape(20.dp)
val pages=listOf("Asosiy" to Icons.Default.Home,"Rasmlar" to Icons.Default.Create,
    "Tarix" to Icons.AutoMirrored.Filled.List,"Sozlamalar" to Icons.Default.Settings)
val scheme=darkColorScheme(primary=lime,onPrimary=background,secondary=lilac,onSecondary=background,
    surface=surface,background=background,onSurface=white,onBackground=white,
    surfaceVariant=raised,onSurfaceVariant=muted,secondaryContainer=raised,
    onSecondaryContainer=lime,outline=Color(0xFF464B61),error=red)

class MainActivity:ComponentActivity() {
    private var shared by mutableStateOf<Intent?>(null)
    private val app get()=application as NexusApp
    override fun onStart(){
        super.onStart()
        app.auth.refresh()
    }
    override fun onCreate(savedInstanceState:Bundle?){
        super.onCreate(savedInstanceState)
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) { app.appUpdate.observe() }
        }
        enableEdgeToEdge(SystemBarStyle.dark(android.graphics.Color.TRANSPARENT),
            SystemBarStyle.dark(0xFF141724.toInt()))
        if(android.os.Build.VERSION.SDK_INT>=33 && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)
                !=android.content.pm.PackageManager.PERMISSION_GRANTED)
            requestPermissions(arrayOf(android.Manifest.permission.POST_NOTIFICATIONS),7)
        if(savedInstanceState==null)shared=intent
        setContent {
            MaterialTheme(colorScheme=scheme) {
                val login by app.auth.state.collectAsStateWithLifecycle()
                val account=login.account
                if(account==null){
                    Surface(color=background,contentColor=white) { LoginScreen(login,app.auth::redeem) }
                }else{
                    LaunchedEffect(account) { if(!account.active()) app.prepareAds() }
                    Nexus(app,shared,this@MainActivity){shared=null}
                    ReadyToInstall(app, this@MainActivity)
                }
            }
        }
    }
    private var awaitingPermission=false
    fun allowInstaller(intent: Intent) {
        awaitingPermission=true
        startActivity(intent)
    }
    override fun onResume() {
        super.onResume()
        if(awaitingPermission){
            awaitingPermission=false
            if(packageManager.canRequestPackageInstalls()) openInstaller()
        }
    }
    fun openInstaller(){
        lifecycleScope.launch { app.appUpdate.install(this@MainActivity) }
    }
    override fun onNewIntent(intent:Intent){
        super.onNewIntent(intent)
        shared=intent
    }
}

@Composable
fun Panel(modifier:Modifier=Modifier,content:@Composable ColumnScope.()->Unit){
    Column(modifier.fillMaxWidth().clip(corners).background(surface).padding(16.dp),space,content=content)
}
@Composable
fun Title(text:String){Text(text,fontSize=24.sp,lineHeight=28.sp,fontWeight=FontWeight.Bold,letterSpacing=(-.6).sp)}
@Composable
fun Sub(text:String,modifier:Modifier=Modifier,color:Color=muted){
    Text(text,modifier,fontSize=13.sp,lineHeight=18.sp,color=color)
}
@Composable
fun Action(text:String,enabled:Boolean=true,onClick:()->Unit){
    Button(onClick,Modifier.fillMaxWidth().heightIn(min=52.dp),enabled=enabled,shape=RoundedCornerShape(16.dp)){
        Text(text,fontWeight=FontWeight.Bold,fontSize=16.sp)
    }
}

@Composable
@OptIn(ExperimentalLayoutApi::class)
private fun Nexus(app:NexusApp,shared:Intent?,activity:MainActivity,consumed:()->Unit){
    var tab by rememberSaveable { mutableIntStateOf(0) }
    var link by rememberSaveable { mutableStateOf("") }
    var pictures by rememberSaveable { mutableStateOf<List<Uri>>(emptyList()) }
    val data by app.result.collectAsStateWithLifecycle()
    val task by app.progress.collectAsStateWithLifecycle()
    val message by app.message.collectAsStateWithLifecycle()
    val engine by app.engine.state.collectAsStateWithLifecycle()
    val records by remember { app.storage.history.observe() }.collectAsStateWithLifecycle(emptyList())
    val snackbar=remember{SnackbarHostState()}
    val list=rememberLazyListState()
    val focus=LocalFocusManager.current
    val scope=rememberCoroutineScope()
    val keyboard=WindowInsets.isImeVisible
    fun page(n:Int){
        focus.clearFocus()
        tab=n
        scope.launch {list.scrollToItem(0)}
    }
    val picker=rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()){uris->
        uris.forEach { runCatching { app.contentResolver.takePersistableUriPermission(it,Intent.FLAG_GRANT_READ_URI_PERMISSION) } }
        pictures=ArrayList((pictures+uris).distinct())
    }
    LaunchedEffect(shared){
        val input=shared ?:return@LaunchedEffect
        if(input.action in listOf(Intent.ACTION_SEND,Intent.ACTION_SEND_MULTIPLE)){
            if(input.type?.startsWith("image/")==true){
                val files=if(input.action==Intent.ACTION_SEND_MULTIPLE)
                    IntentCompat.getParcelableArrayListExtra(input,Intent.EXTRA_STREAM,Uri::class.java).orEmpty()
                else listOfNotNull(IntentCompat.getParcelableExtra(input,Intent.EXTRA_STREAM,Uri::class.java))
                pictures=ArrayList(files.filter{it.scheme=="content"})
                page(1)
            } else {
                link=extractLink(input.getCharSequenceExtra(Intent.EXTRA_TEXT)?.toString().orEmpty()).orEmpty()
                app.result.value=null
                page(0)
            }
        }
        consumed()
    }
    LaunchedEffect(message){
        if(message.isNotBlank()){
            snackbar.showSnackbar(message)
            app.message.compareAndSet(message,"")
        }
    }
    LaunchedEffect(data){
        if(data!=null && tab==0)list.animateScrollToItem(1)
    }
    BackHandler(tab!=0 || data!=null) {
        if(tab!=0)page(0) else app.result.value=null
    }
    Scaffold(containerColor=background,snackbarHost={ SnackbarHost(snackbar) },
        topBar={
            Row(Modifier.fillMaxWidth().statusBarsPadding().padding(horizontal=19.dp,vertical=14.dp),
                verticalAlignment=Alignment.CenterVertically){
                Image(painterResource(R.drawable.logo),null,Modifier.size(36.dp))
                Spacer(Modifier.width(9.dp))
                Text("Nexus",fontWeight=FontWeight.ExtraBold,fontSize=21.sp,letterSpacing=(-.8).sp)
                Text("Down",fontSize=21.sp,letterSpacing=(-.8).sp)
                Spacer(Modifier.weight(1f))
                Row(Modifier.clip(CircleShape).background(surface).clickable{page(3)}.padding(horizontal=12.dp,vertical=8.dp),
                    verticalAlignment=Alignment.CenterVertically){
                    Box(Modifier.size(7.dp).background(if(engine.checking)lilac else lime,CircleShape))
                    Spacer(Modifier.width(7.dp))
                    Sub("yt-dlp",color=white)
                }
            }
        },bottomBar={
            Column(Modifier.imePadding().background(Color(0xFF141724))){
                task?.let { t->
                    Row(Modifier.fillMaxWidth().padding(start=18.dp,end=5.dp),verticalAlignment=Alignment.CenterVertically){
                        Column(Modifier.weight(1f),Arrangement.spacedBy(6.dp)){
                            Sub(t.text+if(t.percent>=0)" · ${t.percent.toInt()}%" else "",color=white)
                            if(t.percent>=0)LinearProgressIndicator({t.percent/100f},Modifier.fillMaxWidth())
                            else LinearProgressIndicator(Modifier.fillMaxWidth())
                        }
                        IconButton(app::cancel){ Icon(Icons.Default.Close,"Bekor qilish") }
                    }
                }
                if(!keyboard) NavigationBar(containerColor=Color(0xFF141724),tonalElevation=0.dp) {
                    pages.forEachIndexed { i,(name,icon)->
                        NavigationBarItem(tab==i,{page(i)},{Icon(icon,name)},label={Text(name,fontSize=11.sp,maxLines=1)},
                            colors=NavigationBarItemDefaults.colors(selectedIconColor=lime,selectedTextColor=lime,
                                indicatorColor=lime.copy(.10f),unselectedIconColor=muted,unselectedTextColor=muted))
                    }
                }
            }
        }
    ){padding->
        Box(Modifier.fillMaxSize().padding(padding),contentAlignment=Alignment.TopCenter){
            LazyColumn(Modifier.widthIn(max=680.dp).fillMaxSize(),state=list,verticalArrangement=space,
                contentPadding=PaddingValues(start=18.dp,end=18.dp,top=5.dp,bottom=28.dp)){
                when(tab){
                    0->{
                        item{
                            Hero(link,task==null,{link=it;app.result.value=null},{
                                focus.clearFocus()
                                app.inspect(link)
                            })
                        }
                        val info=data
                        if(info!=null){
                            item { MediaPanel(info,task==null,{app.result.value=null},
                                {app.ads.gate(activity,app.premium){app.downloadAll(info)}}){f,subs->
                                app.ads.gate(activity,app.premium){app.download(info,f,subs)}} }
                        }else{
                            item{Sites()}
                            item{
                                Row(Modifier.fillMaxWidth().clip(corners).background(Brush.horizontalGradient(
                                    listOf(Color(0xFF2F284B),Color(0xFF201E36)))).clickable {page(1)}.padding(16.dp),
                                    verticalAlignment=Alignment.CenterVertically,horizontalArrangement=space){
                                    Icon(Icons.Default.Create,null,Modifier.background(lilac,RoundedCornerShape(13.dp)).padding(11.dp),tint=background)
                                    Column(Modifier.weight(1f)){
                                        Text("Rasm konvertori",fontWeight=FontWeight.Bold)
                                        Sub("PDF, JPG, PNG va WebP")
                                    }
                                    Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight,null,tint=lilac)
                                }
                            }
                            item{Row(verticalAlignment=Alignment.CenterVertically){
                                Text("So‘nggi fayllar",Modifier.weight(1f),fontWeight=FontWeight.Bold,fontSize=18.sp)
                                TextButton({page(2)}){ Text("Barchasi →") }
                            }}
                            if(records.isEmpty())item{Empty()}
                            items(records.take(3),key={it.uri}){Record(it,app)}
                        }
                    }
                    1->item{PictureTools(pictures,{picker.launch(arrayOf("image/*"))},{pictures=ArrayList(it)},task==null,app)}
                    2->{
                        item{HistoryTitle(app,records.size)}
                        if(records.isEmpty())item{Empty()}
                        items(records,key={it.uri}){Record(it,app)}
                    }
                    3->item{Settings(app,engine,activity)}
                }
            }
        }
    }
}

@Composable
fun Hero(text:String,enabled:Boolean,change:(String)->Unit,inspect:()->Unit){
    val ctx=LocalContext.current
    Column(Modifier.fillMaxWidth().background(Brush.linearGradient(listOf(Color(0xFF2F2A50),surface)),RoundedCornerShape(26.dp))
        .border(1.dp,Color(0xFF423D60),RoundedCornerShape(26.dp)).padding(16.dp),space){
        Row(verticalAlignment=Alignment.CenterVertically){
            Column(Modifier.weight(1.3f),Arrangement.spacedBy(4.dp)){
                Sub("MEDIA YUKLASH",color=lilac)
                Title("Video va audio")
                Text("yuklab oling",fontSize=23.sp,fontWeight=FontWeight.Bold,color=lime,letterSpacing=(-.7).sp)
            }
            DownloadArt(Modifier.weight(1f).aspectRatio(1f))
        }
        OutlinedTextField(text,change,Modifier.fillMaxWidth(),singleLine=true,
            placeholder={Text("Havolani joylang",fontSize=14.sp)},
            trailingIcon={
                if(text.isBlank())TextButton({
                    val pasted=ctx.getSystemService(ClipboardManager::class.java).primaryClip
                        ?.let { if(it.itemCount>0)it.getItemAt(0).text?.toString() else null }.orEmpty()
                    change(extractLink(pasted)?:pasted)
                }){Text("Joylash",color=lilac)}
                else IconButton({change("")}){Icon(Icons.Default.Clear,"Tozalash")}
            },
            keyboardOptions=KeyboardOptions(keyboardType=KeyboardType.Uri,imeAction=ImeAction.Search),
            keyboardActions=KeyboardActions(onSearch={if(enabled)inspect()}),
            shape=RoundedCornerShape(15.dp),colors=OutlinedTextFieldDefaults.colors(
                unfocusedContainerColor=background,focusedContainerColor=background))
        Action("Formatlarni topish",enabled,inspect)
    }
}

@Composable
fun DownloadArt(modifier:Modifier){
    Canvas(modifier){
        val u=size.width/150f
        scale(u,u,Offset.Zero){
            drawCircle(lilac.copy(.10f),65f,Offset(75f,80f))
            fun path(vararg coords:Int):Path=Path().apply{
                moveTo(coords[0].toFloat(),coords[1].toFloat())
                for(i in 2 until coords.size step 2)lineTo(coords[i].toFloat(),coords[i+1].toFloat())
                close()
            }
            for(y in listOf(14,0))translate(0f,y.toFloat()){
                drawPath(path(15,89,75,58,135,89,135,99,75,131,15,99),
                    Brush.horizontalGradient(listOf(Color(0xFF40247E),Color(0xFF745BDB),Color(0xFF34226F)),15f,135f))
                val top=path(15,89,75,57,135,89,75,121)
                drawPath(top,Brush.linearGradient(listOf(lilac,Color(0xFF5843C2)),Offset(25f,60f),Offset(120f,105f)))
                drawPath(top,lilac,style=Stroke(1f))
            }
            drawOval(Color(0x66190E54),Offset(50f,84f),Size(50f,12f))
            val arrow=path(64,14,86,14,86,52,106,52,75,84,44,52,64,52)
            translate(4f,5f){drawPath(arrow,Color(0xFF55BC91))}
            drawPath(arrow,Brush.verticalGradient(listOf(Color(0xFFE8FFAA),lime,Color(0xFF76EAAC)),12f,84f))
            listOf(Offset(23f,44f),Offset(122f,24f)).forEach {p->
                translate(p.x,p.y){drawPath(path(0,-9,2,-2,9,0,2,2,0,9,-2,2,-9,0,-2,-2),lime)}
            }
            drawCircle(lilac,2.8f,Offset(116f,53f))
        }
    }
}
@Composable
fun Sites(){
    Row(Modifier.fillMaxWidth().padding(vertical=6.dp),horizontalArrangement=Arrangement.SpaceEvenly){
        listOf("YouTube" to Color(0xFFFF677B),"Instagram" to Color(0xFFFF85D5),"TikTok" to Color(0xFF6BECE2),
            "Boshqalar" to lilac).forEachIndexed {i,(name,tint)->
            Column(horizontalAlignment=Alignment.CenterHorizontally,verticalArrangement=Arrangement.spacedBy(6.dp)){
                Box(Modifier.size(43.dp).background(surface,RoundedCornerShape(14.dp)),contentAlignment=Alignment.Center){
                    PlatformIcon(i,tint)
                }
                Text(name,color=muted,fontSize=11.sp)
            }
        }
    }
}
@Composable
private fun PlatformIcon(index:Int,tint:Color){
    Canvas(Modifier.size(26.dp)){
        val unit=size.width/24
        scale(unit,unit,Offset.Zero){
            when(index){
                0->{
                    drawRoundRect(Color(0xFFFF344B),Offset(0f,4f),Size(24f,16f),CornerRadius(5f))
                    drawPath(Path().apply{moveTo(10f,8f);lineTo(17f,12f);lineTo(10f,16f);close()},white)
                }
                1->{
                    drawRoundRect(Brush.linearGradient(listOf(Color(0xFF8549F5),Color(0xFFF43676),Color(0xFFFFB740)),
                        Offset(8f,0f),Offset(14f,24f)),size=Size(22f,22f),topLeft=Offset(1f,1f),cornerRadius=CornerRadius(6f))
                    drawRoundRect(white,Offset(5f,5f),Size(14f,14f),CornerRadius(4f),style=Stroke(1.7f))
                    drawCircle(white,3.5f,Offset(12f,12f),style=Stroke(1.7f))
                    drawCircle(white,1f,Offset(16.5f,7.5f))
                }
                2->{
                    val note=Path().apply{
                        moveTo(12f,2f);lineTo(16f,2f);quadraticTo(16f,7f,21f,7f)
                        lineTo(21f,11f);quadraticTo(18f,11f,16f,9f);lineTo(16f,16f)
                        cubicTo(16f,25f,2.5f,25f,2.5f,16f);quadraticTo(2.5f,9f,10f,9f)
                        lineTo(10f,13f);cubicTo(5f,13f,6f,19f,9f,19f);quadraticTo(12f,19f,12f,16f);close()
                    }
                    translate(-1f,-1f){drawPath(note,tint)}
                    translate(1f,1f){drawPath(note,Color(0xFFFF416C))}
                    drawPath(note,white)
                }
                else->for(x in listOf(5f,12f,19f))drawCircle(tint,1.8f,Offset(x,12f))
            }
        }
    }
}
