package uz.nexusdown

import org.json.JSONArray
import org.json.JSONObject
import java.net.URI

fun extractLink(text: String): String? {
    val value = Regex("""https?://[^\s<>"«»]+""", RegexOption.IGNORE_CASE)
        .find(text)?.value?.trimEnd('.', ',', ';', ')', '!', ']', '…') ?: return null
    return runCatching { URI(value).takeIf { !it.host.isNullOrEmpty() && it.userInfo == null }?.toASCIIString() }.getOrNull()
}

enum class Kind { VIDEO, AUDIO, MP3 }
data class Format(
    val id: String, val kind: Kind, val ext: String, val height: Int = 0,
    val bitrate: Int = 0, val bytes: Long = 0, val codec: String = "",
    val needsAudio: Boolean = false, val fps: Int = 0, val note: String = ""
) {
    // YouTube's own quality label (e.g. "1440p" for ultra-wide 2560x1080) when yt-dlp
    // provides it in format_note; falls back to the pixel height otherwise.
    private val quality: String get() =
        Regex("""\d{3,4}p""").find(note)?.value ?: if (height > 0) "${height}p" else ""
    val label: String get() = when (kind) {
        Kind.MP3 -> "MP3"
        Kind.AUDIO -> if (bitrate > 0) "$bitrate kb/s" else "Audio"
        Kind.VIDEO -> quality.ifEmpty { "Video" } + if (fps > 30) " · $fps fps" else ""
    }
    val selector: String get() = when {
        kind == Kind.MP3 -> "bestaudio/best"
        !needsAudio -> id
        ext == "mp4" -> "$id+bestaudio[ext=m4a]/$id+bestaudio"
        ext == "webm" -> "$id+bestaudio[ext=webm]/$id+bestaudio"
        else -> "$id+bestaudio"
    }
}

data class Media(val url: String, val title: String, val author: String, val duration: Int,
                 val formats: List<Format>, val firstEntry: Boolean, val hasSubtitles: Boolean = false,
                 val gallery: Gallery? = null)

// A whole Instagram post taken at once. Its photos are direct image URLs (yt-dlp exposes no
// image "format", so each one is its best thumbnail, downloaded by URL); any video items are
// 1-based playlist indices yt-dlp fetches normally.
data class Gallery(val images: List<String>, val videoItems: List<Int>) {
    val count: Int get() = images.size + videoItems.size
    val photos: Int get() = images.size
    val videos: Int get() = videoItems.size
}

// Hosts whose posts are galleries rather than one playable stream.
private val GALLERY_HOST = Regex("""^https?://([^/]+\.)?instagram\.com/""", RegexOption.IGNORE_CASE)
fun isGallerySource(url: String) = GALLERY_HOST.containsMatchIn(url)

private fun JSONObject.hasVideoStream(): Boolean {
    optJSONArray("formats")?.let { for (i in 0 until it.length()) {
        val v = it.optJSONObject(i)?.optString("vcodec").orEmpty()
        if (v.isNotEmpty() && v != "none") return true
    } }
    return optString("ext").lowercase() in setOf("mp4", "mkv", "webm", "mov")
}
// yt-dlp orders thumbnails worst-to-best, so the last http one is the full-resolution image.
private fun JSONObject.bestThumb(): String? {
    val th = optJSONArray("thumbnails") ?: return null
    for (i in th.length() - 1 downTo 0) {
        val u = th.optJSONObject(i)?.optString("url").orEmpty()
        if (u.startsWith("http")) return u
    }
    return null
}

// A gallery for an Instagram post, or null when it is a single playable video/reel.
private fun galleryOf(entries: JSONArray?, root: JSONObject): Gallery? {
    if (entries != null && entries.length() > 0) {
        val images = mutableListOf<String>()
        val videos = mutableListOf<Int>()
        for (i in 0 until entries.length()) {
            val e = entries.optJSONObject(i)
            val img = if (e != null && !e.hasVideoStream()) e.bestThumb() else null
            if (img != null) images.add(img) else videos.add(i + 1)
        }
        return Gallery(images, videos)
    }
    // Lone post: a photo (no video, but an image) is a 1-item gallery; a reel falls through to the picker.
    if (!root.hasVideoStream()) root.bestThumb()?.let { return Gallery(listOf(it), emptyList()) }
    return null
}

private fun JSONObject.field(key: String) = optString(key).takeUnless { it=="null" }.orEmpty()
private fun readFormat(f: JSONObject): Format? {
    val id=f.field("format_id")
    if (!id.matches(Regex("[A-Za-z0-9_.-]+")) || f.optBoolean("has_drm")) return null
    val ext=f.field("ext").lowercase()
    if (ext in listOf("mhtml","jpg","webp","png","gif","json") || f.field("protocol")=="mhtml") return null
    val video=f.field("vcodec")
    val audio=f.field("acodec")
    val isAudio = video=="none" || (video.isEmpty() && ext in setOf("m4a","aac","opus","ogg","mp3","flac","wav"))
    if (isAudio && audio=="none") return null
    return Format(id, if(isAudio) Kind.AUDIO else Kind.VIDEO, ext, f.optInt("height"),
        f.optDouble("abr",f.optDouble("tbr",0.0)).toInt(),
        f.optLong("filesize").takeIf { it>0 } ?: f.optLong("filesize_approx"),
        (if(isAudio) audio else video).substringBefore('.').take(10), !isAudio && audio=="none",
        f.optDouble("fps",0.0).toInt(), f.field("format_note"))
}

fun parseMedia(link: String, json: String): Media {
    val root=JSONObject(json)
    val entries=root.optJSONArray("entries")
    // Instagram carousels (and lone photos) have no single stream to pick: take the whole post.
    if (isGallerySource(link)) {
        galleryOf(entries, root)?.takeIf { it.count > 0 }?.let {
            return galleryMedia(link, entries?.optJSONObject(0) ?: root, root, it)
        }
    }
    val data=entries?.optJSONObject(0) ?: root
    val raw=data.optJSONArray("formats")
    val options=if(raw==null || raw.length()==0) listOfNotNull(readFormat(data))
        else (0 until raw.length()).mapNotNull { raw.optJSONObject(it)?.let(::readFormat) }
    // Keep only the best codec/container per quality tier, then the five highest tiers.
    val audio=options.filter { it.kind==Kind.AUDIO }.sortedByDescending { it.bitrate }
        .distinctBy { it.label }.take(5)
    val video=options.filter { it.kind==Kind.VIDEO && (!it.needsAudio || audio.isNotEmpty()) }
        .sortedWith(compareByDescending<Format> { it.height }.thenByDescending { it.fps }
            .thenBy { it.needsAudio }.thenBy { it.ext!="mp4" })
        .distinctBy { it.label }.take(5)
    val all=buildList {
        addAll(video)
        if(audio.isNotEmpty() || video.isNotEmpty()) add(Format("mp3-convert",Kind.MP3,"mp3"))
        addAll(audio)
    }.distinctBy { it.kind to it.id }
    require(all.isNotEmpty()) { "Ovozli video yoki audio formati topilmadi." }
    val subs=data.optJSONObject("subtitles")?.length() ?: 0
    val autoSubs=data.optJSONObject("automatic_captions")?.length() ?: 0
    return Media(link,data.field("title").ifBlank { "NexusDown" },data.field("uploader")
        .ifBlank { data.field("extractor") },data.optInt("duration"),all,entries!=null,subs+autoSubs>0)
}

private fun galleryMedia(link: String, head: JSONObject, root: JSONObject, gallery: Gallery): Media {
    val title = head.field("title").ifBlank { root.field("title") }.ifBlank { "Instagram" }
    val author = head.field("uploader").ifBlank { root.field("uploader") }.ifBlank { head.field("extractor") }
    return Media(link, title, author, 0, emptyList(), false, false, gallery)
}

data class Policy(val nightly: Boolean=true, val automatic: Boolean=true, val wifiOnly: Boolean=false) {
    val name get()=if(nightly) "nightly" else "stable"
    fun allowed(manual:Boolean, online:Boolean, wifi:Boolean) =
        (manual || automatic) && online && (!wifiOnly || wifi)
}
