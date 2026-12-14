package uz.nexusdown

import android.content.ContentValues
import android.content.Context
import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.ImageDecoder
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.pdf.PdfDocument
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.webkit.MimeTypeMap
import androidx.room.*
import androidx.core.graphics.createBitmap
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.Flow
import java.io.File
import java.io.OutputStream
import java.text.SimpleDateFormat
import java.util.*

@Entity(tableName="history")
data class Saved(
    @PrimaryKey val uri:String, val title:String, val type:String, val size:Long,
    val source:String, val label:String, val created:Long=System.currentTimeMillis()
)

@Dao
interface History {
    @Query("SELECT * FROM history ORDER BY created DESC")
    fun observe(): Flow<List<Saved>>
    @Insert(onConflict=OnConflictStrategy.REPLACE) suspend fun save(file:Saved)
    @Delete suspend fun remove(file:Saved)
    @Query("DELETE FROM history") suspend fun clear()
}

@Database(entities=[Saved::class], version=1, exportSchema=true)
abstract class LocalDatabase:RoomDatabase() {
    abstract fun history():History
}

enum class Output(val ext:String,val mime:String){
    PDF("pdf","application/pdf"), JPG("jpg","image/jpeg"), PNG("png","image/png"), WEBP("webp","image/webp")
}

class Storage(private val app:Context) {
    val history=Room.databaseBuilder(app,LocalDatabase::class.java,"downloads.db").build().history()
    private val resolver=app.contentResolver

    private suspend fun publish(name:String,mime:String,source:String,label:String,write:(OutputStream)->Unit){
        currentCoroutineContext().ensureActive()
        val row=ContentValues().apply{
            put(MediaStore.MediaColumns.DISPLAY_NAME,name)
            put(MediaStore.MediaColumns.RELATIVE_PATH,Environment.DIRECTORY_DOWNLOADS+"/NexusDown")
            put(MediaStore.MediaColumns.MIME_TYPE,mime)
            put(MediaStore.MediaColumns.IS_PENDING,1)
        }
        val uri=checkNotNull(resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI,row)){"Fayl yaratilmadi."}
        try {
            checkNotNull(resolver.openOutputStream(uri)).buffered().use(write)
            currentCoroutineContext().ensureActive()
            withContext(NonCancellable) {
                val bytes=resolver.openFileDescriptor(uri,"r")?.use{it.statSize} ?: 0
                check(bytes>0){"Fayl bo‘sh."}
                row.clear()
                row.put(MediaStore.MediaColumns.IS_PENDING,0)
                check(resolver.update(uri,row,null,null)==1)
                val actual=resolver.query(uri,arrayOf(MediaStore.MediaColumns.DISPLAY_NAME),null,null,null)
                    ?.use { if(it.moveToFirst()) it.getString(0) else null } ?: name
                history.save(Saved(uri.toString(),actual,mime,bytes,source,label))
            }
        } catch(e:Exception) {
            resolver.delete(uri,null,null)
            throw e
        }
    }

    suspend fun saveMedia(media:Media,format:Format,file:File){
        val stem=media.title.replace(Regex("""[\\/:*?"<>|\p{Cntrl}]"""),"_")
            .trim(' ','.').take(65).ifBlank{"NexusDown"}
        val ext=file.extension.lowercase()
        val mime=when{
            ext=="mp3" -> "audio/mpeg"
            ext=="m4a" -> "audio/mp4"
            format.kind==Kind.AUDIO && ext=="webm" -> "audio/webm"
            else -> MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext) ?: "application/octet-stream"
        }
        publish("$stem.$ext",mime,media.url,format.label){out->file.inputStream().use{it.copyTo(out)}}
    }

    suspend fun saveGallery(media:Media,files:List<File>){
        val base=media.title.replace(Regex("""[\\/:*?"<>|\p{Cntrl}]"""),"_")
            .trim(' ','.').take(55).ifBlank{"NexusDown"}
        files.forEachIndexed { i,file->
            currentCoroutineContext().ensureActive()
            val ext=file.extension.lowercase()
            val mime=MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext) ?: "application/octet-stream"
            val label=if(ext in setOf("jpg","jpeg","png","webp","heic","heif","gif","bmp")) "Rasm" else "Video"
            val name=if(files.size==1) "$base.$ext" else "${base}_${i+1}.$ext"
            publish(name,mime,media.url,label){out->file.inputStream().use{it.copyTo(out)}}
        }
    }

    private fun decode(uri:Uri,limit:Int):Bitmap {
        return ImageDecoder.decodeBitmap(ImageDecoder.createSource(resolver,uri)){decoder,info,_->
            decoder.allocator=ImageDecoder.ALLOCATOR_SOFTWARE
            val w=info.size.width
            val h=info.size.height
            val ratio=limit.toDouble()/maxOf(w,h)
            if(ratio<1)decoder.setTargetSize(maxOf(1,(w*ratio).toInt()),maxOf(1,(h*ratio).toInt()))
        }
    }

    @Suppress("DEPRECATION")
    private fun encode(b:Bitmap,format:Output,out:OutputStream,quality:Int){
        val codec=when(format){
            Output.JPG -> Bitmap.CompressFormat.JPEG
            Output.WEBP -> if(Build.VERSION.SDK_INT>=30) Bitmap.CompressFormat.WEBP_LOSSY else Bitmap.CompressFormat.WEBP
            Output.PNG -> Bitmap.CompressFormat.PNG
            Output.PDF -> error("PDF")
        }
        val rgb=if(format==Output.JPG && b.hasAlpha())createBitmap(b.width,b.height,Bitmap.Config.ARGB_8888)
            .also { android.graphics.Canvas(it).apply {drawColor(Color.WHITE);drawBitmap(b,0f,0f,null)} } else b
        try {check(rgb.compress(codec,quality,out)){"Rasm saqlanmadi."}}
        finally {if(rgb!==b) rgb.recycle()}
    }

    suspend fun convert(inputs:List<Uri>,format:Output,quality:Int,progress:(Int)->Unit) {
        val stamp=SimpleDateFormat("yyyyMMdd_HHmmss",Locale.US).format(Date())
        val job=currentCoroutineContext()
        if(format==Output.PDF){
            publish("NexusDown_$stamp.pdf",format.mime,"","${inputs.size} sahifa"){out->
                val pdf=PdfDocument()
                try {
                    inputs.forEachIndexed {i,uri->
                        job.ensureActive()
                        progress(i)
                        val bmp=decode(uri,2200)
                        try {
                            val wide=bmp.width>bmp.height
                            val w=if(wide)842 else 595
                            val h=if(wide)595 else 842
                            val page=pdf.startPage(PdfDocument.PageInfo.Builder(w,h,i+1).create())
                            try {
                                val scale=minOf((w-24f)/bmp.width,(h-24f)/bmp.height)
                                val x=(w-bmp.width*scale)/2
                                val y=(h-bmp.height*scale)/2
                                page.canvas.drawColor(Color.WHITE)
                                page.canvas.drawBitmap(bmp,null,RectF(x,y,w-x,h-y),Paint(Paint.FILTER_BITMAP_FLAG))
                            } finally {pdf.finishPage(page)}
                        } finally {bmp.recycle()}
                    }
                    pdf.writeTo(out)
                } finally {pdf.close()}
            }
        }else inputs.forEachIndexed {i,uri->
            progress(i)
            publish("NexusDown_${stamp}_${i+1}.${format.ext}",format.mime,"",format.name){out->
                val bitmap=decode(uri,4096)
                try {encode(bitmap,format,out,quality)}finally{bitmap.recycle()}
            }
        }
    }
}
