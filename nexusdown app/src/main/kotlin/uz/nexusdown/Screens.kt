package uz.nexusdown

import android.content.Intent
import android.graphics.ImageDecoder
import android.net.Uri
import android.text.format.Formatter
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material.icons.automirrored.filled.List
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowLeft
import androidx.core.net.toUri
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.*
import kotlinx.coroutines.*
import java.text.DateFormat
import java.util.Date

@Composable
fun MediaPanel(data:Media,enabled:Boolean,dismiss:()->Unit,downloadAll:()->Unit,download:(Format,Boolean)->Unit){
    val ctx=LocalContext.current
    val video=remember(data){data.formats.filter{it.kind==Kind.VIDEO}}
    val audio=remember(data){data.formats.filter{it.kind!=Kind.VIDEO}}
    var showVideo by rememberSaveable(data.url){mutableStateOf(video.isNotEmpty())}
    var subtitles by rememberSaveable(data.url){mutableStateOf(false)}
    val list=if(showVideo)video else audio
    var selected by rememberSaveable(data.url,showVideo){mutableIntStateOf(0)}
    Panel{
        Row(verticalAlignment=Alignment.CenterVertically){
            Column(Modifier.weight(1f),Arrangement.spacedBy(4.dp)){
                Text(data.title,fontWeight=FontWeight.Bold,fontSize=18.sp,maxLines=3,overflow=TextOverflow.Ellipsis)
                Sub(listOfNotNull(data.author.takeIf{it.isNotBlank()},data.duration.takeIf{it>0}?.let{
                    "%d:%02d".format(it/60,it%60)
                }).joinToString("  •  "))
            }
            IconButton(dismiss){ Icon(Icons.Default.Close,"Yopish") }
        }
        val g=data.gallery
        if(g!=null){
            Sub("To‘plam  •  "+galleryCount(g),color=lilac)
            Sub("Barcha fayllar asl sifatda Download/NexusDown papkasiga saqlanadi.")
            Action("Barchasini yuklash (${g.count})",enabled){downloadAll()}
        }else{
            val choice=list.getOrNull(selected)?:list.first()
            if(data.firstEntry)Sub("To‘plamdagi birinchi fayl",color=lilac)
            Row(horizontalArrangement=space){
                if(video.isNotEmpty())FilterChip(showVideo,{showVideo=true},{Text("Video · ${video.size}")})
                FilterChip(!showVideo,{showVideo=false},{Text("Audio va MP3")})
            }
            key(showVideo){
                LazyColumn(Modifier.fillMaxWidth().heightIn(max=306.dp),verticalArrangement=Arrangement.spacedBy(6.dp)){
                    itemsIndexed(list){i,item->
                        val active=item==choice
                        Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(13.dp))
                            .background(if(active) lime.copy(.10f) else background)
                            .border(1.dp,if(active)lime else raised,RoundedCornerShape(13.dp))
                            .clickable{selected=i}.padding(horizontal=10.dp,vertical=12.dp),
                            verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(8.dp)){
                            Column(Modifier.weight(1f)){
                                Text(item.label,fontWeight=FontWeight.Bold,color=if(active)lime else white)
                                Sub(if(item.kind==Kind.MP3)"FFmpeg bilan aylantirish" else
                                    listOf(item.ext.uppercase(),item.codec,"#${item.id}").filter{it.isNotEmpty()}.joinToString(" · "))
                            }
                            if(item.bytes>0)Sub((if(item.needsAudio)"≈ " else "")+Formatter.formatShortFileSize(ctx,item.bytes))
                            RadioButton(active,null)
                        }
                    }
                }
            }
            if(choice.needsAudio)Sub("Ovoz alohida yuklanadi va FFmpeg orqali videoga qo‘shiladi.",color=lilac)
            if(showVideo && data.hasSubtitles)Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically,
                horizontalArrangement=space){
                Column(Modifier.weight(1f)){
                    Text("Subtitrlar bilan",fontWeight=FontWeight.Medium)
                    Sub("Mavjud subtitrlar (en · ru · uz) videoga joylanadi.")
                }
                Switch(subtitles,{subtitles=it})
            }
            Action("${choice.label} yuklash",enabled){download(choice,subtitles && showVideo)}
        }
    }
}

private fun galleryCount(g:Gallery):String = when {
    g.videos==0 -> "${g.photos} ta rasm"
    g.photos==0 -> "${g.videos} ta video"
    else -> "${g.photos} ta rasm, ${g.videos} ta video"
}

@Composable
private fun Thumb(uri:Uri){
    val ctx=LocalContext.current
    val image by produceState<ImageBitmap?>(null,uri){
        value=withContext(Dispatchers.IO){
            runCatching {
                ImageDecoder.decodeBitmap(ImageDecoder.createSource(ctx.contentResolver,uri)){ decoder,info,_->
                    decoder.setTargetSampleSize((maxOf(info.size.width,info.size.height)/240).coerceAtLeast(1))
                }.asImageBitmap()
            }.getOrNull()
        }
    }
    Box(Modifier.size(86.dp).clip(RoundedCornerShape(12.dp)).background(raised)){
        image?.let{Image(it,null,Modifier.fillMaxSize(),contentScale=ContentScale.Crop)}
    }
}

@Composable
fun PictureTools(uris:List<Uri>,pick:()->Unit,change:(List<Uri>)->Unit,enabled:Boolean,app:NexusApp){
    var kind by rememberSaveable{mutableStateOf(Output.PDF)}
    var quality by rememberSaveable {mutableFloatStateOf(90f)}
    Column(verticalArrangement=space){
        Title("Rasm konvertori")
        Sub("Rasmlar telefoningizda qayta ishlanadi. Internet kerak emas.")
        Column(Modifier.fillMaxWidth().clip(corners).background(surface)
            .border(1.dp,lilac.copy(.45f),corners).clickable(enabled,onClick=pick).padding(23.dp),
            verticalArrangement=space,horizontalAlignment=Alignment.CenterHorizontally){
            Icon(Icons.Default.AddCircle,null,Modifier.size(36.dp),tint=lilac)
            Text(if(uris.isEmpty())"Rasmlarni tanlash" else "Yana rasm qo‘shish",fontWeight=FontWeight.Bold)
        }
        if(uris.isNotEmpty()){
            Row(verticalAlignment=Alignment.CenterVertically){
                Text("${uris.size} ta rasm",Modifier.weight(1f))
                TextButton({change(emptyList())},enabled=enabled){Text("Tozalash")}
            }
            LazyRow(horizontalArrangement=space){
                itemsIndexed(uris){i,uri->
                    Column(horizontalAlignment=Alignment.CenterHorizontally){
                        Thumb(uri)
                        Row(verticalAlignment=Alignment.CenterVertically){
                            Text("${i+1}",color=muted)
                            if(i>0)IconButton({change(uris.toMutableList().apply{add(i-1,removeAt(i))})},
                                Modifier.size(36.dp),enabled=enabled){Icon(Icons.AutoMirrored.Filled.KeyboardArrowLeft,"Oldinga surish")}
                            IconButton({change(uris.toMutableList().apply{removeAt(i)})},Modifier.size(36.dp),enabled=enabled){
                                Icon(Icons.Default.Close,"Olib tashlash",tint=red)
                            }
                        }
                    }
                }
            }
        }
        Panel{
            Text("Natija formati",fontWeight=FontWeight.Bold)
            Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(5.dp)){
                Output.entries.forEach{out->
                    Text(out.name,Modifier.weight(1f).clip(RoundedCornerShape(12.dp))
                        .background(if(kind==out)lime else raised).clickable{kind=out}
                        .padding(vertical=14.dp),textAlign=androidx.compose.ui.text.style.TextAlign.Center,
                        fontSize=13.sp,fontWeight=FontWeight.Bold,color=if(kind==out)background else white)
                }
            }
            if(kind==Output.JPG || kind==Output.WEBP){
                Sub("Sifat  •  ${quality.toInt()}%")
                Slider(quality,{quality=it},valueRange=40f..100f,steps=11)
            }
            Sub(if(kind==Output.PDF)"Tanlangan rasmlar bitta A4 hujjatiga tartib bilan joylanadi."
                else "Har bir rasm alohida saqlanadi. Eng uzun tomon 4096 pikselgacha.")
            Action("${kind.name} yaratish",enabled&&uris.isNotEmpty()){app.convert(uris,kind,quality.toInt())}
        }
        Sub("Saqlash joyi  •  Download/NexusDown")
    }
}

@Composable
fun Empty(){
    Panel{
        Icon(Icons.AutoMirrored.Filled.List,null,tint=lilac)
        Text("Hozircha fayllar yo‘q",fontWeight=FontWeight.SemiBold)
        Sub("Yuklangan video, audio va tayyor hujjatlar shu yerda ko‘rinadi.")
    }
}
@Composable
fun HistoryTitle(app:NexusApp,count:Int){
    var confirm by remember{mutableStateOf(false)}
    Row(verticalAlignment=Alignment.CenterVertically){
        Title("Tarix")
        Spacer(Modifier.weight(1f))
        if(count>0)TextButton({confirm=true}){Text("Tozalash",color=red)}
    }
    if(confirm)AlertDialog(onDismissRequest={confirm=false},title={Text("Tarix tozalansinmi?")},
        text={Text("Yuklangan fayllar telefonda qoladi.")},
        confirmButton={TextButton({app.scope.launch{app.storage.history.clear()};confirm=false}){Text("Tozalash")}},
        dismissButton={TextButton({confirm=false}){Text("Bekor qilish")}})
}
@Composable
fun Record(file:Saved,app:NexusApp){
    val ctx=LocalContext.current
    var menu by remember{mutableStateOf(false)}
    val uri=file.uri.toUri()
    fun launch(send:Boolean){
        val action=if(send)Intent(Intent.ACTION_SEND).apply{type=file.type;putExtra(Intent.EXTRA_STREAM,uri)}
            else Intent(Intent.ACTION_VIEW).setDataAndType(uri,file.type)
        action.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        runCatching{
            ctx.contentResolver.openFileDescriptor(uri,"r")?.close()
            ctx.startActivity(if(send)Intent.createChooser(action,"Ulashish") else action)
        }.onFailure {app.message.value="Fayl yoki uni ochadigan ilova topilmadi."}
    }
    Row(Modifier.fillMaxWidth().clip(corners).background(surface).clickable{launch(false)}.padding(12.dp),
        verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(10.dp)){
        Icon(if(file.type.startsWith("video") || file.type.startsWith("audio"))Icons.Default.PlayArrow else Icons.Default.Create,
            null,Modifier.background(raised,RoundedCornerShape(14.dp)).padding(10.dp),tint=lilac)
        Column(Modifier.weight(1f)){
            Text(file.title,maxLines=2,overflow=TextOverflow.Ellipsis,fontWeight=FontWeight.Medium)
            Sub("${file.label} · ${Formatter.formatShortFileSize(ctx,file.size)}")
            Sub(DateFormat.getDateTimeInstance(DateFormat.SHORT,DateFormat.SHORT).format(Date(file.created)))
        }
        Box{
            IconButton({menu=true}){Icon(Icons.Default.MoreVert,"Fayl amallari")}
            DropdownMenu(menu,{menu=false}){
                DropdownMenuItem({Text("Ulashish")},{menu=false;launch(true)})
                DropdownMenuItem({Text("Tarixdan olib tashlash")},{menu=false;app.scope.launch{app.storage.history.remove(file)}})
            }
        }
    }
}

@Composable
private fun Toggle(text:String,value:Boolean,enabled:Boolean,onChange:(Boolean)->Unit){
    Row(Modifier.fillMaxWidth(),verticalAlignment=Alignment.CenterVertically,horizontalArrangement=space){
        Text(text,Modifier.weight(1f),fontSize=15.sp)
        Switch(value,onChange,enabled=enabled)
    }
}
@Composable
fun Settings(app:NexusApp,state:EngineState,activity:MainActivity){
    val policy=state.policy
    val appState by app.appUpdate.state.collectAsStateWithLifecycle()
    Column(verticalArrangement=space){
        Title("Sozlamalar")
        val login by app.auth.state.collectAsStateWithLifecycle()
        login.account?.let { AccountPanel(it, app.auth::logout) }
        Panel{
            Text("yt-dlp",color=lilac,fontWeight=FontWeight.Bold)
            Text(state.version,fontSize=23.sp,fontWeight=FontWeight.Bold)
            if(state.checkedAt>0)Sub("Oxirgi tekshiruv • "+DateFormat.getDateTimeInstance(
                DateFormat.SHORT,DateFormat.SHORT).format(Date(state.checkedAt)))
            HorizontalDivider(color=raised)
            Text("Yangilash kanali",fontWeight=FontWeight.Medium)
            Row(horizontalArrangement=space){
                listOf(true,false).forEach{night->
                    FilterChip(policy.nightly==night,{app.preferences(policy.copy(nightly=night))},
                        {Text(if(night)"nightly" else "stable")},enabled=!state.checking,
                        leadingIcon=if(policy.nightly==night){{Icon(Icons.Default.Check,null)}}else null)
                }
            }
            Sub(if(policy.nightly)"Tuzatishlar tezroq keladigan tungi nashrlar." else "Barqaror nashrlar.")
            Toggle("Avtomatik yangilash",policy.automatic,!state.checking){app.preferences(policy.copy(automatic=it))}
            Toggle("Faqat Wi-Fi’da",policy.wifiOnly,!state.checking){app.preferences(policy.copy(wifiOnly=it))}
            Sub("Bu cheklov yt-dlp va yangi APK yuklashlariga tegishli. Roumingda APK yuklanmaydi.")
            Action("yt-dlp'ni yangilash",!state.checking){app.update()}
            if(state.checking)LinearProgressIndicator(Modifier.fillMaxWidth())
            if(state.message.isNotEmpty())Sub(state.message,color=lilac)
        }
        Panel{
            Text("Ilova yangilanishi",color=lilac,fontWeight=FontWeight.Bold)
            Text("NexusDown ${appState.current}",fontSize=23.sp,fontWeight=FontWeight.Bold)
            val rel=appState.available
            if(rel!=null){
                Sub("Yangi versiya • ${rel.name}",color=lime)
                if(rel.notes.isNotBlank())Sub(rel.notes)
                when {
                    appState.tracking -> {
                        val fraction=appState.progress
                        val ctx=LocalContext.current
                        if(fraction!=null){
                            LinearProgressIndicator({fraction},Modifier.fillMaxWidth())
                            val done=Formatter.formatShortFileSize(ctx,appState.downloaded)
                            val total=Formatter.formatShortFileSize(ctx,appState.total)
                            Sub("${(fraction*100).toInt()}%   •   $done / $total",color=white)
                        }else LinearProgressIndicator(Modifier.fillMaxWidth())
                    }
                    appState.phase==UpdatePhase.READY -> Action("O‘rnatish",!appState.working){activity.openInstaller()}
                    appState.phase==UpdatePhase.FAILED -> Action("Qayta urinish",!appState.working){app.downloadApp()}
                    else -> Action("Yangilanishni yuklash",!appState.working){app.downloadApp()}
                }
                if(!appState.tracking)TextButton(onClick={app.checkApp()},enabled=!appState.working) {
                    Text("Yangi versiyani tekshirish")
                }
            } else {
                Action("Yangilanishni tekshirish",!appState.working){app.checkApp()}
            }
            if(appState.working && !appState.tracking)LinearProgressIndicator(Modifier.fillMaxWidth())
            if(appState.message.isNotEmpty())Sub(appState.message,color=lilac)
        }
        Panel{
            Text("NexusDown  •  Native v${BuildConfig.VERSION_NAME}",fontWeight=FontWeight.Bold)
            Sub("Android • Kotlin va Jetpack Compose")
            Sub("Yuklashlar va konvertatsiya telefonda bajariladi. Fayllar Download/NexusDown ichida, tarix esa ilovaning Room bazasida saqlanadi.")
            Sub("yt-dlp · youtubedl-android · FFmpeg · QuickJS")
        }
    }
}

@Composable
fun ReadyToInstall(app:NexusApp, activity:MainActivity) {
    val update by app.appUpdate.state.collectAsStateWithLifecycle()
    val release=update.available ?: return
    var dismissed by rememberSaveable(release.code){mutableStateOf(false)}
    if(update.phase==UpdatePhase.READY && !dismissed) {
        AlertDialog(
            onDismissRequest={dismissed=true},
            title={Text("Yangilanish tayyor")},
            text={Text("NexusDown ${release.name} yuklab olindi. Hozir o‘rnatasizmi? Keyinroq Sozlamalardan ham o‘rnatishingiz mumkin.")},
            dismissButton={TextButton(onClick={dismissed=true}){Text("Keyinroq")}},
            confirmButton={TextButton(enabled=!update.working,onClick={
                dismissed=true
                activity.openInstaller()
            }){Text("O‘rnatish")}}
        )
    }
}
