package uz.nexusdown

import org.junit.Assert.*
import org.junit.Test

class FormatsTest {
    @Test fun sharedCaptions(){
        assertEquals("https://youtu.be/abc?t=1",extractLink("Sarlavha https://youtu.be/abc?t=1. #link"))
        assertNull(extractLink("file:///private/path"))
        assertNull(extractLink("--config-location /tmp/foo"))
        assertNull(extractLink("https://invalid@host/abc"))
    }
    @Test fun videoAndAudio(){
        val item=parseMedia("https://example.org/item","""{"title":"Title","formats":[
            {"format_id":"sb0","ext":"mhtml","vcodec":"images"},
            {"format_id":"22","height":720,"ext":"mp4","vcodec":"avc1","acodec":"aac"},
            {"format_id":"137","height":1080,"ext":"mp4","vcodec":"avc1","acodec":"none"},
            {"format_id":"140","ext":"m4a","vcodec":"none","abr":128,"acodec":"aac"},
            {"format_id":"43","height":2160,"ext":"mp4","has_drm":true}
        ]}""")
        assertEquals(listOf("137","22","mp3-convert","140"),item.formats.map{it.id})
        assertEquals("137+bestaudio[ext=m4a]/137+bestaudio",item.formats.first().selector)
        assertEquals("22",item.formats[1].selector)
        assertEquals("bestaudio/best",item.formats[2].selector)
        assertEquals("128 kb/s",item.formats.last().label)
    }
    @Test fun albumAndWebm(){
        val item=parseMedia("https://example.org/link","""{"entries":[{"title":"A","formats":[
            {"format_id":"v","height":360,"ext":"webm","acodec":"none"},
            {"format_id":"a","vcodec":"none","ext":"webm"}]}]}""")
        assertTrue(item.firstEntry)
        assertEquals("v+bestaudio[ext=webm]/v+bestaudio",item.formats.first().selector)
    }
    @Test fun audioOnly(){
        val item=parseMedia("https://example.org/audio","""{"title":"A","ext":"mp3","format_id":"0","vcodec":"none"}""")
        assertEquals(listOf(Kind.MP3,Kind.AUDIO),item.formats.map{it.kind})
    }
    @Test fun ultrawideUsesYoutubeLabel(){
        // Ultra-wide 2560x1080 clip: YouTube calls the top stream "1440p" though its
        // pixel height is 1080, and the 1920x810 stream "1080p". Labels must follow
        // format_note, not the raw height.
        val item=parseMedia("https://example.org/uw","""{"title":"UW","formats":[
            {"format_id":"400","height":1080,"width":2560,"ext":"mp4","vcodec":"av01","acodec":"none","format_note":"1440p"},
            {"format_id":"137","height":810,"width":1920,"ext":"mp4","vcodec":"avc1","acodec":"none","format_note":"1080p"},
            {"format_id":"140","ext":"m4a","vcodec":"none","abr":128,"acodec":"aac"}
        ]}""")
        assertEquals("1440p",item.formats[0].label)
        assertEquals("1080p",item.formats[1].label)
    }
    @Test fun instagramCarouselGallery(){
        // Carousel: 2 photos (images as yt-dlp thumbnails) + 1 video. Taken whole, not via the picker.
        val item=parseMedia("https://www.instagram.com/p/ABC/","""{"title":"Post","entries":[
            {"thumbnails":[{"url":"https://cdn/a_s.jpg","width":320},{"url":"https://cdn/a_full.jpg","width":1440}]},
            {"thumbnails":[{"url":"https://cdn/b_full.jpg","width":1080}]},
            {"ext":"mp4","formats":[{"format_id":"1","ext":"mp4","vcodec":"avc1","acodec":"aac"}]}
        ]}""")
        assertTrue(item.formats.isEmpty())
        assertEquals(3,item.gallery?.count)
        assertEquals(2,item.gallery?.photos)
        assertEquals(1,item.gallery?.videos)
        assertEquals("https://cdn/a_full.jpg",item.gallery?.images?.first())
        assertEquals(listOf(3),item.gallery?.videoItems)
    }
    @Test fun instagramSinglePhotoGallery(){
        val item=parseMedia("https://instagram.com/p/XYZ/","""{"title":"Photo","thumbnails":[{"url":"https://cdn/p.jpg","width":1080}]}""")
        assertEquals(1,item.gallery?.count)
        assertEquals(1,item.gallery?.photos)
        assertEquals("https://cdn/p.jpg",item.gallery?.images?.first())
        assertTrue(item.formats.isEmpty())
    }
    @Test fun instagramReelStillPicks(){
        // A lone Instagram reel (no entries, a real video) still uses the format picker.
        val item=parseMedia("https://www.instagram.com/reel/RRR/","""{"title":"Reel","formats":[
            {"format_id":"0","height":720,"ext":"mp4","vcodec":"avc1","acodec":"aac"}]}""")
        assertNull(item.gallery)
        assertTrue(item.formats.isNotEmpty())
    }
    @Test fun updateRules(){
        val standard=Policy()
        assertEquals("nightly",standard.name)
        assertTrue(standard.allowed(false,true,false))
        assertFalse(standard.allowed(true,false,true))
        val manual=Policy(nightly=false,automatic=false,wifiOnly=true)
        assertEquals("stable",manual.name)
        assertFalse(manual.allowed(false,true,true))
        assertFalse(manual.allowed(true,true,false))
        assertTrue(manual.allowed(true,true,true))
    }
}
