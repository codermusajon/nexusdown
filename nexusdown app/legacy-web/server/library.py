"""Search, playback, music recognition and expiring media links."""
import asyncio
import mimetypes
import re
import secrets
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlparse

from django.conf import settings
from django.core.cache import cache
from django.http import Http404, HttpResponse, StreamingHttpResponse
from django.utils.http import content_disposition_header
from django.views.decorators.http import require_safe
from django.db.models import F

from downloader import views, services
from downloader.models import DownloadRecord
from telegram_bot.bot import media
from telegram_bot.models import TelegramUser
from common import identity, Problem, require, allow_search, keep, recall, quota, linked, rate

MAX_BYTES = max(1, settings.BOT_LINK_MAX_MB)*1024**2
TTL = max(1, settings.BOT_LINK_HOURS)*3600
STORE = settings.MOBILE_DIR / "files"
STORE.mkdir(exist_ok=True)
TYPES = {".mp3":"audio/mpeg", ".webm":"video/webm", ".mp4":"video/mp4",
         ".m4a":"audio/mp4", ".ogg":"audio/ogg", ".opus":"audio/ogg"}

def cleanup():
    if cache.add("nexus_cleanup", True, 300):
        services.cleanup_old_downloads(STORE, TTL)

def inspect(request, data):
    source = media.normalize_url(str(data.get("url","")).strip())
    require(views.is_safe_public_url(source), "Ochiq media havolasini kiriting.")
    premium, consume = allow_search(request)
    result = services.YtDlpService.inspect_url(source)
    require(result.get("status")=="success", result.get("error") or "Media topilmadi.")
    options = media.build_options(result, premium, MAX_BYTES)
    require(options or result.get("audio_url"), "Media topilmadi.")
    title = (result.get("title") or "NexusDown")[:350]
    item = dict(source=source, title=title, artist=result.get("uploader") or "",
                audio=result.get("audio_url") or result.get("fallback_url") or "",
                prefer=media.uses_direct_audio(result), options=options)
    consume()
    DownloadRecord.objects.create(title=title, original_url=source, status="completed",
        media_type="file" if result.get("files") else "video" if options else "audio",
        format_label=f"{len(options)} variant", client_ip=views.get_client_ip(request),
        **views.record_owner_fields(request))
    cards = []
    for index, f in enumerate(options):
        link = f["url"] if not f["locked"] else ""
        if f["kind"]=="file":
            link=views.make_gdrive_link(request,link,f["filename"] or title,source)
        cards.append(dict(index=index,kind=f["kind"],label=f["label"],height=f["height"],
                          size=f["size"],ext=f["ext"],link=link,locked=f["locked"]))
    album=[options.index(o) for o in media.carousel_items(options)]
    if len(album)<2 and all(c["kind"]=="photo" for c in cards):
        album=[c["index"] for c in cards if not c["locked"]]
    item["album"]=album
    playable=[c for c in cards if not c["locked"] and c["kind"]=="video"]
    best=max(playable,key=lambda c:c["height"],default={}).get("index")
    return dict(token=keep(request,item),title=title,artist=item["artist"],cover=result.get("thumbnail"),
                duration=result.get("duration_str"),cards=cards,album=album,best=best,
                audio=item["audio"] if (not cards or any(c["kind"]=="video" for c in cards)) else "",
                youtube=(urlparse(source).hostname or "").lower() in {"youtube.com","www.youtube.com","m.youtube.com","youtu.be"},
                quota=quota(request)[0])

def search(request,data):
    query = " ".join(str(data.get("q","")).split())[:100]
    require(len(query)>=2, "Kamida ikki belgi yozing.")
    _, consume = allow_search(request)
    results = media.search_youtube(query, 8)
    require(results, "Qo‘shiq topilmadi. Boshqa nom bilan izlang.")
    consume()
    for row in results:
        row["token"]=keep(request, dict(source=row["url"],title=row["title"],artist=row["uploader"],
                                       audio="",prefer=False,options=[]))
    return dict(results=results,quota=quota(request)[0])

def audio_file(item, work):
    require(services.FFMPEG_PATH, "Serverda FFmpeg topilmadi.")
    path=media.download_audio(item["source"], work, MAX_BYTES, item["title"], item["artist"],
                              item["audio"],item["prefer"])
    require(path.lower().endswith(".mp3"), "MP3 yaratilmayapti.")
    return path

def choose(request,data):
    item=recall(request,data.get("token"))
    key=str(data.get("index","mp3"))
    if key in ("mp3","original"):
        require(not item["options"] or any(f["kind"]=="video" for f in item["options"]), "Audio mavjud emas.")
        return item, None, key
    require(key.isdigit() and int(key)<len(item["options"]))
    option=item["options"][int(key)]
    if option["locked"] or (option["kind"]=="video" and option["height"]>1080 and not quota(request)[0]["is_premium"]):
        raise Problem("Bu sifat Premium uchun.",403)
    return item,option,key

def prepare(request,data):
    item,opt,key = choose(request,data)
    cached=item.get("ready",{}).get(key)
    if cached and cache.get("file:"+cached["id"]) and (STORE/cached["id"]).is_file():
        return cached
    rate(request,"downloads",settings.DOWNLOADS_PER_HOUR_GUEST,settings.DOWNLOADS_PER_HOUR_USER)
    cleanup()
    with TemporaryDirectory(dir=settings.MOBILE_DIR) as work:
        kind=opt["kind"] if opt else "audio"
        if key=="mp3":
            path=audio_file(item,work)
        elif key=="original":
            require(item["audio"], "Asl audio oqimi yo‘q.")
            path=media.download_direct(item["audio"],work,MAX_BYTES,fallback_ext="m4a")
        elif kind=="video":
            path=media.download_video(item["source"],opt,work,None if quota(request)[0]["is_premium"] else 1080,MAX_BYTES)
        else:
            path=media.download_direct(opt["url"],work,MAX_BYTES,filename=opt["filename"],fallback_ext=opt["ext"])
        path=Path(path)
        size=path.stat().st_size
        require(0<size<=MAX_BYTES, "Fayl hajmi ruxsat etilgan chegaradan tashqarida.")
        suffix=path.suffix.lower()
        if not re.fullmatch(r"\.[a-z0-9]{1,10}", suffix):
            suffix="."+((opt or {}).get("ext") or "bin")
        stem=media.safe_filename(item["title"])
        if key=="original" and suffix in (".mp4",".webm",".mkv",".bin"):
            # A fallback may be a muxed video instead of a separate audio stream.
            out=str(Path(work)/"audio-only.m4a")
            proc=media._ffmpeg(["-y","-i",str(path),"-vn","-c:a","aac","-b:a","192k",out])
            require(proc.returncode==0, "Audioni ajratib bo‘lmadi.")
            path=Path(out)
            suffix=".m4a"
            size=path.stat().st_size
        name=media.safe_filename(opt["filename"]) if kind=="file" and opt["filename"] else stem+suffix
        fid=secrets.token_urlsafe(32)
        shutil.move(str(path),STORE/fid)
        info=dict(id=fid, path="/mobile/file/"+fid+"/",name=name,size=size,kind=kind,hours=TTL//3600,
                  mime=TYPES.get(suffix) or mimetypes.guess_type(name)[0] or "application/octet-stream")
        cache.set("file:"+fid,info,TTL)
        item.setdefault("ready",{})[key]=info
        cache.set("mobile:"+data["token"],(identity(request),item),1800)
        tg=linked(request)
        if tg and request.session.get("use_tg"):
            from telegram_bot.bot import repo
            from asgiref.sync import async_to_sync
            async_to_sync(repo.log_download)(tg,item["title"],item["source"],"audio" if kind=="audio" else "file" if kind=="file" else "video",suffix[1:],size)
        elif kind=="audio":
            DownloadRecord.objects.create(title=item["title"][:500],original_url=item["source"],media_type="audio",
                format_label=suffix[1:].upper(),file_size=size,status="completed",client_ip=views.get_client_ip(request),
                **views.record_owner_fields(request))
        return info

@require_safe
def stream(request, fid):
    info=cache.get("file:"+fid)
    path=STORE/fid
    if not info or not path.is_file():
        raise Http404
    size=path.stat().st_size
    header=request.headers.get("Range","")
    match=re.fullmatch(r"bytes=(\d*)-(\d*)",header)
    start,end=0,size-1
    if match and any(match.groups()):
        a,b=match.groups()
        if a:
            start=int(a)
            end=min(end,int(b)) if b else end
        else:
            start=max(0,size-int(b))
        if start>end:
            return HttpResponse(status=416, headers={"Content-Range":f"bytes */{size}"})
    def chunks():
        remaining=end-start+1
        with path.open("rb") as src:
            src.seek(start)
            while remaining:
                part=src.read(min(131072,remaining))
                if not part:
                    break
                remaining-=len(part)
                yield part
    res=StreamingHttpResponse(chunks(),status=206 if match else 200, content_type=info["mime"])
    if match:
        res["Content-Range"]=f"bytes {start}-{end}/{size}"
    res["Content-Length"]=end-start+1
    res["Accept-Ranges"]="bytes"
    res["Content-Disposition"]=content_disposition_header(
        request.GET.get("download")=="1" or info["kind"]=="file",info["name"])
    res["Content-Security-Policy"]="default-src 'none'; sandbox"
    res["Cache-Control"]="private, no-store"
    return res

async def identify(path):
    from telegram_bot.bot.shazam import SongRecognizer
    recognizer=SongRecognizer()
    try:
        return await recognizer.recognize_file(path)
    finally:
        await recognizer.close()

def recognize(request,data):
    rate(request,"recognize",settings.BOT_SHAZAM_PER_HOUR,settings.BOT_SHAZAM_PER_HOUR)
    require(services.FFMPEG_PATH, "FFmpeg topilmadi.")
    with TemporaryDirectory(dir=settings.MOBILE_DIR) as work:
        upload=request.FILES.get("clip")
        if upload:
            require(0<upload.size<=100*1024**2,"100 MB gacha audio yoki video tanlang.")
            # Decode only uploaded bytes, with no URL or local playlist access.
            src=Path(work)/"source"
            with src.open("wb") as file:
                for part in upload.chunks():
                    file.write(part)
            path=str(Path(work)/"sample.wav")
            with src.open("rb") as file:
                proc=subprocess.run([services.FFMPEG_PATH,"-loglevel","error","-protocol_whitelist","pipe",
                    "-i","pipe:0","-vn","-t","240","-ac","1","-ar","16000",path],
                    stdin=file,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=90)
            if proc.returncode:
                # MP4 cameras often put the seek table at the end of the file.
                proc=media._ffmpeg(["-y","-protocol_whitelist","file","-format_whitelist",
                    "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi","-i",str(src),"-vn","-t","240","-ar","16000","-ac","1",path])
            require(proc.returncode==0,"Audio yo‘li o‘qilmadi. Boshqa parcha tanlang.")
        else:
            item=recall(request,data.get("token"))
            cached=item.get("ready",{}).get("mp3",{}).get("id")
            path=str(STORE/cached) if cached and (STORE/cached).is_file() else audio_file(item,work)
        track=asyncio.run(identify(path))
        require(track,"Qo‘shiq aniqlanmadi. Tiniqroq 10–15 soniyalik parcha bilan urinib ko‘ring.")
        tg=linked(request)
        if tg and request.session.get("use_tg"):
            TelegramUser.objects.filter(pk=tg.pk).update(shazam_count=F("shazam_count")+1)
        return {"track":track}
