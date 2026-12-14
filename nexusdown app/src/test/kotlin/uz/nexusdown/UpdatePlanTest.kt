package uz.nexusdown

import android.app.DownloadManager as DM
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class UpdatePlanTest {
    private fun manifest() = JSONObject().apply {
        put("versionCode",10)
        put("versionName","1.7")
        put("apks", JSONObject().put("x86","$SERVER/app/32.apk")
            .put("x86_64","$SERVER/app/64.apk").put("universal","$SERVER/app/all.apk"))
        put("sizes",JSONObject().put("x86_64",90000000L))
        put("sha256", JSONObject().put("x86_64","a".repeat(64)))
    }

    @Test fun preferredAbiAndMetadata() {
        val r=Release.select(manifest(),listOf("x86_64","x86"))
        assertEquals("NexusDown-v10-x86_64.apk",r.fileName)
        assertEquals(90000000L,r.bytes)
        assertEquals("a".repeat(64),r.sha256)
        assertEquals("$SERVER/app/64.apk",r.url)
    }

    @Test fun compatibleFallbackOnly() {
        val json=manifest()
        assertEquals("universal",Release.select(json,listOf("arm64-v8a")).abi)
        json.getJSONObject("apks").remove("universal")
        assertThrows(NoSuchElementException::class.java){Release.select(json,listOf("arm64-v8a"))}
    }

    @Test fun previousManifestStillAccepted() {
        val json=manifest()
        json.remove("sizes")
        json.remove("sha256")
        val result=Release.select(json,listOf("x86_64"))
        assertEquals(-1L,result.bytes)
        assertEquals("",result.sha256)
    }

    @Test fun rejectUnexpectedApk() {
        for(url in listOf("http://example.org/file.apk","$SERVER/app/../other.apk","$SERVER/app/f.txt",
            "$SERVER.invalid/app/demo.apk")){
            val json=manifest()
            json.getJSONObject("apks").put("x86",url)
            assertThrows(IllegalArgumentException::class.java){Release.select(json,listOf("x86"))}
        }
        val json=manifest()
        json.getJSONObject("sizes").put("x86_64",MAX_APK+1)
        assertThrows(IllegalArgumentException::class.java){Release.select(json,listOf("x86_64"))}
    }

    @Test fun cleanupIsLimitedToOldUpdatePackages() {
        val keep=Release.select(manifest(),listOf("x86_64"))
        assertTrue(obsoleteApk("NexusDown-v8-x86.apk",9,keep))
        assertTrue(obsoleteApk("NexusDown-v10-x86.apk",9,keep))
        assertFalse(obsoleteApk(keep.fileName,9,keep))
        assertTrue(obsoleteApk(keep.fileName,10,null))
        for(file in listOf("video.mp4","update.apk","NexusDown-v11-arm64-v8a.apk",
            "NexusDown-v9-x86.apk.part","NexusDown-v9-x86_64.mp3")){
            assertFalse(obsoleteApk(file,9,keep))
        }
    }

    @Test fun activeStatesCannotStartDuplicateJobs() {
        for(s in listOf(DM.STATUS_RUNNING,DM.STATUS_PENDING,DM.STATUS_PAUSED)){
            assertTrue(Transfer(1,s,0,0,0).active)
        }
        assertFalse(Transfer(1,DM.STATUS_FAILED,0,0,0).active)
        assertFalse(Transfer(1,DM.STATUS_SUCCESSFUL,0,0,0).active)
    }

    @Test fun pauseAndFailureAreDistinct() {
        val wifi=Transfer(2,DM.STATUS_PAUSED,DM.PAUSED_QUEUED_FOR_WIFI,3,10)
        assertTrue(wifi.pausedMessage().contains("Wi-Fi"))
        assertTrue(wifi.copy(reason=DM.PAUSED_WAITING_FOR_NETWORK).pausedMessage().contains("Internet"))
        assertTrue(wifi.copy(reason=DM.ERROR_INSUFFICIENT_SPACE).failureMessage().contains("Joy"))
        assertTrue(wifi.copy(reason=503).failureMessage().contains("503"))
    }

    @Test fun progressCopesWithUnknownTotal() {
        val s=AppUpdateState("1.6",phase=UpdatePhase.PAUSED,downloaded=40,total=100)
        assertTrue(s.tracking)
        assertEquals(.4f,s.progress!!,.0001f)
        assertEquals(1f,s.copy(downloaded=101).progress!!,.0001f)
        assertNull(s.copy(total=-1).progress)
    }
}
