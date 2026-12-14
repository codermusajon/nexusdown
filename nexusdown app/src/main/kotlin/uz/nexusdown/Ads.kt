package uz.nexusdown

import android.app.Activity
import android.content.Context
import com.google.android.gms.ads.AdError
import com.google.android.gms.ads.AdRequest
import com.google.android.gms.ads.FullScreenContentCallback
import com.google.android.gms.ads.LoadAdError
import com.google.android.gms.ads.interstitial.InterstitialAd
import com.google.android.gms.ads.interstitial.InterstitialAdLoadCallback

// Shows one interstitial before a free user's download. NexusDown's own AdMob interstitial
// unit (account pub-7228302827288463); the matching app id lives in AndroidManifest.xml.
private const val INTERSTITIAL_UNIT = "ca-app-pub-7228302827288463/5524187082"

class Ads {
    private var interstitial: InterstitialAd? = null
    private var loading = false

    fun preload(context: Context) {
        if(loading || interstitial!=null) return
        loading = true
        InterstitialAd.load(context, INTERSTITIAL_UNIT, AdRequest.Builder().build(),
            object: InterstitialAdLoadCallback() {
                override fun onAdLoaded(ad: InterstitialAd){ interstitial=ad; loading=false }
                override fun onAdFailedToLoad(error: LoadAdError){ interstitial=null; loading=false }
            })
    }

    // Runs [proceed] exactly once. Premium users and anyone with no ad ready proceed at once;
    // otherwise the ad is shown first and the download starts when it is dismissed. Ads never
    // block a download — a show failure still proceeds.
    fun gate(activity: Activity, premium: Boolean, proceed: ()->Unit) {
        val ad = interstitial
        if(premium){ proceed(); return }
        if(ad==null){ proceed(); preload(activity.applicationContext); return }
        interstitial = null
        ad.fullScreenContentCallback = object: FullScreenContentCallback() {
            override fun onAdDismissedFullScreenContent(){ proceed(); preload(activity) }
            override fun onAdFailedToShowFullScreenContent(e: AdError){ proceed(); preload(activity) }
        }
        ad.show(activity)
    }
}
