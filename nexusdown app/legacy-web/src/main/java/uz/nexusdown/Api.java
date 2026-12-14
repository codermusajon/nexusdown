package uz.nexusdown;

import android.content.ContentResolver;
import android.content.ContentValues;
import android.net.Uri;
import android.provider.MediaStore;
import java.io.*;
import java.net.*;

final class Api {
    static final String LOCAL="http://127.0.0.1:8000";
    static String validate(String value) throws Exception {
        if(value.equals(LOCAL)) return value;
        URI u=new URI(value);
        if(!"https".equals(u.getScheme()) || u.getHost()==null || u.getUserInfo()!=null
                || u.getQuery()!=null || u.getFragment()!=null || !u.getPath().matches("/?"))
            throw new IOException("HTTPS server manzilini kiriting.");
        return "https://"+u.getRawAuthority();
    }
    static void download(ContentResolver resolver,String origin,String path,String name,String cookies) throws IOException {
        if(!path.matches("/(mobile/file/[a-zA-Z0-9_-]{43}|download/[0-9a-fA-F-]{36})/"))
            throw new IOException("Fayl manzili yaroqsiz.");
        HttpURLConnection c=(HttpURLConnection)new URL(origin+path).openConnection();
        c.setInstanceFollowRedirects(false);
        c.setConnectTimeout(15000);
        c.setReadTimeout(240000);
        if(cookies!=null) c.setRequestProperty("Cookie",cookies);
        try {
            int code=c.getResponseCode();
            String mime=c.getContentType();
            if(code!=200 || (mime!=null && mime.startsWith("text/html")))
                throw new IOException("Faylni qayta tayyorlang (HTTP "+code+").");
            ContentValues v=new ContentValues();
            String clean=name.replaceAll("[^\\p{L}\\p{N}_. -]","_").replaceFirst("^[. ]+","");
            v.put(MediaStore.MediaColumns.DISPLAY_NAME,clean.isEmpty()?"NexusDown":clean);
            v.put(MediaStore.MediaColumns.RELATIVE_PATH,"Download/NexusDown");
            v.put(MediaStore.MediaColumns.IS_PENDING,1);
            if(mime!=null) v.put(MediaStore.MediaColumns.MIME_TYPE,mime.split(";")[0]);
            Uri file=resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI,v);
            if(file==null) throw new IOException("Saqlash uchun joy yo‘q.");
            try {
                long size=0;
                try(InputStream in=c.getInputStream(); OutputStream out=resolver.openOutputStream(file)){
                    if(out==null) throw new IOException("Fayl ochilmadi.");
                    byte[] buffer=new byte[65536];
                    int n;
                    while((n=in.read(buffer))!=-1){out.write(buffer,0,n);size+=n;}
                }
                if(size==0 || (c.getContentLengthLong()>0 && c.getContentLengthLong()!=size))
                    throw new IOException("Fayl to‘liq yuklanmadi.");
                v.clear();
                v.put(MediaStore.MediaColumns.IS_PENDING,0);
                resolver.update(file,v,null,null);
            } catch(Exception e){ resolver.delete(file,null,null); throw e; }
        } finally { c.disconnect(); }
    }
}
