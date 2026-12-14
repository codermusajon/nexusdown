package uz.nexusdown;

import android.Manifest;
import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.view.*;
import android.webkit.*;
import android.widget.*;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;
import org.json.*;

public final class MainActivity extends Activity {
    private WebView web;
    private String origin;
    private String start;
    private ValueCallback<Uri[]> picker;
    private PermissionRequest microphone;
    private final Map<String,Uri> incoming=new ConcurrentHashMap<>();
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private boolean ready;
    private View full;
    private WebChromeClient.CustomViewCallback fullCallback;

    @Override protected void onCreate(Bundle state){
        super.onCreate(state);
        origin=getPreferences(0).getString("origin",Api.LOCAL);
        start=origin+"/mobile/ui/";
        FrameLayout root=new FrameLayout(this);
        root.setBackgroundColor(Color.rgb(13,15,24));
        root.setOnApplyWindowInsetsListener((v,w)->{
            v.setPadding(w.getSystemWindowInsetLeft(),w.getSystemWindowInsetTop(),
                    w.getSystemWindowInsetRight(),w.getSystemWindowInsetBottom());
            return w;
        });
        web=new WebView(this);
        web.setBackgroundColor(Color.rgb(13,15,24));
        root.addView(web);
        setContentView(root);
        WebSettings options=web.getSettings();
        if(android.os.Build.VERSION.SDK_INT>=33){
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT,this::goBack);
        }
        // Only the packaged page may occupy this WebView. No frames or remote scripts.
        enableBundledUi(options);
        options.setDomStorageEnabled(true);
        options.setAllowFileAccess(false);
        options.setAllowContentAccess(false);
        options.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        web.addJavascriptInterface(new Device(),"Nexus");
        web.setWebViewClient(new WebViewClient(){
            @Override public boolean shouldOverrideUrlLoading(WebView view,WebResourceRequest req){
                if(req.hasGesture()) external(req.getUrl().toString());
                return true;
            }
            @Override public WebResourceResponse shouldInterceptRequest(WebView view,WebResourceRequest req){
                String url=req.getUrl().toString();
                try {
                    if(url.startsWith(start)){
                        String file=url.substring(start.length());
                        if(file.isEmpty()) file="index.html";
                        Uri shared=incoming.remove(file);
                        if(shared!=null && !req.isForMainFrame()){
                            ContentResolver cr=getContentResolver();
                            return new WebResourceResponse(cr.getType(shared),null,cr.openInputStream(shared));
                        }
                        if(file.matches("index\\.html|app\\.css|(app|library|images|account|icons)\\.js")){
                            String mime=file.endsWith(".html")?"text/html":file.endsWith(".css")?"text/css":"application/javascript";
                            return new WebResourceResponse(mime,"UTF-8",getAssets().open("ui/"+file));
                        }
                        return denied();
                    }
                }catch(Exception e){return denied();}
                return req.isForMainFrame()?denied():null;
            }
            private WebResourceResponse denied(){
                return new WebResourceResponse("text/plain","UTF-8",403,"Blocked",null,new ByteArrayInputStream(new byte[0]));
            }
            @Override public void onPageFinished(WebView view,String url){
                if(!ready && start.equals(url)){
                    ready=true;
                    receive(getIntent());
                }
            }
        });
        web.setWebChromeClient(new WebChromeClient(){
            @Override public boolean onShowFileChooser(WebView view,ValueCallback<Uri[]> callback,FileChooserParams params){
                if(picker!=null) picker.onReceiveValue(null);
                picker=callback;
                Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE);
                String types=String.join(",",params.getAcceptTypes());
                i.setType(types.contains("image")?"image/*":"*/*");
                if(types.contains("audio")) i.putExtra(Intent.EXTRA_MIME_TYPES,new String[]{"audio/*","video/*"});
                i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE,params.getMode()==FileChooserParams.MODE_OPEN_MULTIPLE);
                try{startActivityForResult(i,41);}catch(Exception e){picker.onReceiveValue(null);picker=null;}
                return true;
            }
            @Override public void onPermissionRequest(PermissionRequest request){
                if(!request.getOrigin().toString().replaceFirst("/$","").equals(origin) ||
                   !Arrays.asList(request.getResources()).contains(PermissionRequest.RESOURCE_AUDIO_CAPTURE) || microphone!=null){
                    request.deny(); return;
                }
                if(checkSelfPermission(Manifest.permission.RECORD_AUDIO)==PackageManager.PERMISSION_GRANTED)
                    request.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE});
                else {
                    microphone=request;
                    requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO},42);
                }
            }
            @Override public void onPermissionRequestCanceled(PermissionRequest r){if(r==microphone) microphone=null;}
            @Override public void onShowCustomView(View view,CustomViewCallback callback){
                full=view; fullCallback=callback; root.addView(view,new FrameLayout.LayoutParams(-1,-1));
            }
            @Override public void onHideCustomView(){
                if(full==null)return;
                root.removeView(full); full=null;fullCallback.onCustomViewHidden();
            }
        });
        web.loadUrl(start);
    }

    @Override public void onRequestPermissionsResult(int code,String[] permissions,int[] results){
        super.onRequestPermissionsResult(code,permissions,results);
        if(code==42 && microphone!=null){
            if(results.length>0 && results[0]==PackageManager.PERMISSION_GRANTED)
                microphone.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE});
            else microphone.deny();
            microphone=null;
        }
    }
    @Override protected void onActivityResult(int code,int outcome,Intent intent){
        super.onActivityResult(code,outcome,intent);
        if(code!=41 || picker==null)return;
        ArrayList<Uri> files=new ArrayList<>();
        if(outcome==RESULT_OK && intent!=null){
            ClipData clip=intent.getClipData();
            if(clip!=null) for(int i=0;i<clip.getItemCount();i++)files.add(clip.getItemAt(i).getUri());
            else if(intent.getData()!=null)files.add(intent.getData());
        }
        files.removeIf(uri->uri==null || !"content".equals(uri.getScheme()));
        picker.onReceiveValue(files.isEmpty()?null:files.toArray(new Uri[0]));
        picker=null;
    }
    @Override protected void onNewIntent(Intent intent){
        super.onNewIntent(intent);
        if(ready) receive(intent);else setIntent(intent);
    }
    private void receive(Intent intent){
        if(!Intent.ACTION_SEND.equals(intent.getAction()) && !Intent.ACTION_SEND_MULTIPLE.equals(intent.getAction()))return;
        String text=intent.getStringExtra(Intent.EXTRA_TEXT);
        JSONArray files=new JSONArray();
        ClipData clip=intent.getClipData();
        if(clip!=null) for(int i=0;i<Math.min(clip.getItemCount(),50);i++){
            Uri uri=clip.getItemAt(i).getUri();
            if(uri==null || !"content".equals(uri.getScheme()) ||
               checkUriPermission(uri,android.os.Process.myPid(),android.os.Process.myUid(),Intent.FLAG_GRANT_READ_URI_PERMISSION)!=PackageManager.PERMISSION_GRANTED)continue;
            String key="in-"+UUID.randomUUID();
            incoming.put(key,uri); files.put(key);
        }
        web.evaluateJavascript("receiveShared("+JSONObject.quote(text==null?"":text)+","+files+")",null);
        setIntent(new Intent());
    }
    private void external(String address){
        Uri uri=Uri.parse(address);
        if(!"https".equals(uri.getScheme()) && !address.startsWith(origin+"/"))return;
        try{startActivity(new Intent(Intent.ACTION_VIEW,uri));}
        catch(Exception e){toast("Brauzer topilmadi.");}
    }
    private void toast(String s){
        runOnUiThread(()->Toast.makeText(getApplicationContext(),s,Toast.LENGTH_LONG).show());
    }
    private void settings(){
        EditText e=new EditText(this);
        e.setSingleLine(true); e.setText(origin);
        new AlertDialog.Builder(this).setTitle("NexusDown serveri").setView(e)
            .setNeutralButton("USB",(d,w)->change(Api.LOCAL))
            .setNegativeButton("Bekor qilish",null)
            .setPositiveButton("Saqlash",(d,w)->change(e.getText().toString().trim())).show();
    }
    private void change(String address){
        try{
            String next=Api.validate(address);
            getPreferences(0).edit().putString("origin",next).apply();
            recreate();
        }catch(Exception e){toast(e.getMessage());}
    }
    private final class Device {
        @JavascriptInterface public void settings(){runOnUiThread(MainActivity.this::settings);}
        @JavascriptInterface public void open(String url){runOnUiThread(()->external(url));}
        @JavascriptInterface public void copy(String value){
            runOnUiThread(()->getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("NexusDown",value)));
        }
        @JavascriptInterface public void share(String value){
            runOnUiThread(()->startActivity(Intent.createChooser(new Intent(Intent.ACTION_SEND).setType("text/plain")
                .putExtra(Intent.EXTRA_TEXT,value),"Ulashish")));
        }
        @JavascriptInterface public void paste(){
            runOnUiThread(()->{
                ClipData clip=getSystemService(ClipboardManager.class).getPrimaryClip();
                if(clip!=null && clip.getItemCount()>0)
                    web.evaluateJavascript("pasteLink("+JSONObject.quote(String.valueOf(clip.getItemAt(0).getText()))+")",null);
            });
        }
        @JavascriptInterface public void save(String path,String name){
            String cookies=CookieManager.getInstance().getCookie(origin+"/");
            worker.execute(()->{
                try{
                    Api.download(getContentResolver(),origin,path,name,cookies);
                    toast("Download/NexusDown • "+name);
                }catch(Exception e){toast("Saqlanmadi. "+e.getMessage());}
            });
        }
        @JavascriptInterface public void exit(){runOnUiThread(()->moveTaskToBack(true));}
    }
    @android.annotation.SuppressLint("SetJavaScriptEnabled")
    private static void enableBundledUi(WebSettings settings){
        settings.setJavaScriptEnabled(true);
    }
    @Override public boolean onKeyUp(int code,KeyEvent event){
        if(code==KeyEvent.KEYCODE_BACK && android.os.Build.VERSION.SDK_INT<33){
            if(!event.isCanceled())goBack();
            return true;
        }
        return super.onKeyUp(code,event);
    }
    private void goBack(){
        if(full!=null){web.getWebChromeClient().onHideCustomView();return;}
        web.evaluateJavascript("window.backApp ? backApp() : Nexus.exit()",null);
    }
    @Override protected void onPause(){
        super.onPause();
        web.evaluateJavascript("window.stopCapture && stopCapture()",null);
        CookieManager.getInstance().flush();
    }
    @Override protected void onDestroy(){
        worker.shutdown();
        web.destroy();
        super.onDestroy();
    }
}
