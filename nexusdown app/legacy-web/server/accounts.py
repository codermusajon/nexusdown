"""Mobile authentication, Telegram delivery, and separately authorized bot administration."""
import asyncio
import hashlib
import hmac
import secrets
import threading
from pathlib import Path

from asgiref.sync import async_to_sync
from django.conf import settings
from django.core.cache import cache
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from django.utils.html import escape
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.cache import never_cache

from downloader import views
from downloader.models import UserProfile
from telegram_bot.bot import repo
from telegram_bot.models import TelegramUser
from common import require, recall, linked, quota, rate, identity, Problem

@never_cache
@ensure_csrf_cookie
def google_page(request):
    page=(Path(__file__).parent/"google.html").read_text(encoding="utf-8")
    return HttpResponse(page.replace("CLIENT_ID",escape(settings.GOOGLE_CLIENT_ID)))

def google(request,data):
    require(settings.GOOGLE_CLIENT_ID and not settings.GOOGLE_CLIENT_ID.startswith("YOUR_"),"Google sozlanmagan.")
    rate(request,"google",30,30)
    if data.get("credential"):
        token=str(data["credential"])
        info=views.verify_google_id_token(token,settings.GOOGLE_CLIENT_ID)
        require(info and info.get("email") and str(info.get("email_verified","")).lower()=="true","Google tasdiqlamadi.")
        code=secrets.token_hex(6).upper()
        cache.set("google:"+code,token,120)
        return dict(code=code)
    key="google:"+str(data.get("code","")).replace(" ","").upper()[:16]
    token=cache.get(key)
    require(token and cache.delete(key),"Kod yaroqsiz yoki 2 daqiqa o‘tgan.")
    # Only the verified token is exchanged. The app completes login with the project's Google endpoint.
    return dict(credential=token)

def account(request):
    tg=linked(request)
    user=request.user
    identity(request)
    result=dict(quota=quota(request)[0],support=settings.BOT_SUPPORT_USERNAME,telegram=None,
        google=bool(settings.GOOGLE_CLIENT_ID),bot=bool(settings.BOT_TOKEN),using_tg=False,user=None)
    if user.is_authenticated:
        p=user.profile
        result["user"]=dict(name=user.get_full_name() or user.username, email=user.email,
            is_staff=user.is_staff or user.is_superuser,avatar=request.session.get("user_avatar"),
            is_premium=p.is_premium_active,until=p.premium_expires_at,
            count=views.records_for(request).count())
    if tg:
        result["using_tg"]=bool(request.session.get("use_tg"))
        result["telegram"]=tg_info(tg)
        result["telegram"]["admin"]=tg.is_admin
        result["telegram"]["today"]=repo._sync_quota(tg)
    return result

def tg_info(tg):
    return dict(id=str(tg.telegram_id),username=tg.username,name=tg.full_name,is_premium=tg.is_premium_active,
                until=tg.premium_expires_at,downloads=tg.downloads_count,shazam=tg.shazam_count,banned=tg.is_banned)

def resolve(value):
    key=str(value).strip().lstrip("@")
    require(0<len(key)<=32)
    if key.isdigit():
        require(0<int(key)<2**63)
        return TelegramUser.objects.filter(telegram_id=int(key)).first()
    return TelegramUser.objects.filter(username__iexact=key).first()

async def bot_request(method, **kwargs):
    from telegram_bot.bot.app import build_bot
    async with build_bot() as bot:
        return await getattr(bot,method)(**kwargs)

def telegram(request,data):
    require(request.user.is_authenticated,"Avval sayt hisobiga kiring.",403)
    command=data.get("action")
    key="pair:"+identity(request)
    if command=="unlink":
        request.session.pop("mobile_tg",None)
        request.session.pop("use_tg",None)
        cache.delete(key)
        return account(request)
    if command=="start":
        require(settings.BOT_TOKEN,"Serverda bot sozlanmagan.")
        rate(request,"pair",4,6)
        target=resolve(data.get("id",""))
        require(target and not target.is_banned,"Botda /start ni bosing va Telegram ID ni tekshiring.")
        require(cache.add(f"pairwait:{target.pk}",True,90),"Yangi kod uchun 90 soniya kuting.")
        code=f"{secrets.randbelow(1000000):06}"
        asyncio.run(bot_request("send_message",chat_id=target.telegram_id,parse_mode=None,
            text=f"NexusDown • {request.user.username} hisobini ulash kodi {code}. 5 daqiqaga amal qiladi. Kodni boshqalarga bermang."))
        cache.set(key,(target.pk,code),300)
        return dict(sent=True)
    if command=="verify":
        rate(request,"otp",10,18)
        pair=cache.get(key)
        require(pair,"Yangi kod so‘rang.")
        attempts="tries:"+key+pair[1]
        cache.add(attempts,0,300)
        if cache.incr(attempts)>4:
            cache.delete(key)
            raise Problem("Urinishlar tugadi. Yangi kod so‘rang.")
        require(hmac.compare_digest(str(data.get("code","")).encode(),pair[1].encode()) and cache.delete(key),
                "Kod noto‘g‘ri yoki eskirgan.")
        target=TelegramUser.objects.get(pk=pair[0],is_banned=False)
        request.session["mobile_tg"]={"uid":request.user.pk,"tg":target.telegram_id}
        request.session["use_tg"]=target.is_premium_active or not request.user.profile.is_premium_active
        request.session.cycle_key()
        return account(request)
    tg=linked(request)
    require(tg,"Telegram hisobini ulang.",403)
    if command=="mode":
        request.session["use_tg"]=bool(data.get("enabled"))
        return account(request)
    if command=="history":
        return dict(history=[dict(title=r.title,original_url=r.original_url,created_at=timezone.localtime(r.created_at).strftime("%d.%m %H:%M"),
            media_type=r.media_type,format_label=r.format_label) for r in async_to_sync(repo.history)(tg,30)])
    if command=="album":
        from aiogram.types import FSInputFile, InputMediaPhoto, InputMediaVideo
        from library import prepare, STORE
        rate(request,"tg_album",0,10)
        album=recall(request,data.get("token")).get("album",[])
        require(len(album)>1,"Bu postda albom mavjud emas.")
        files=[prepare(request,dict(token=data["token"],index=i)) for i in album]
        require(all(f["size"]<=settings.BOT_UPLOAD_LIMIT_MB*1024**2 for f in files),
                "Albomdagi fayl Telegram limitidan katta.")
        for start in range(0,len(files),10):
            chunk=files[start:start+10]
            if len(chunk)==1:
                telegram(request,dict(action="send",token=data["token"],index=album[start]))
                continue
            group=[]
            for f in chunk:
                cls=InputMediaVideo if f["kind"]=="video" else InputMediaPhoto
                group.append(cls(media=FSInputFile(STORE/f["id"],filename=f["name"])))
            asyncio.run(bot_request("send_media_group",chat_id=tg.telegram_id,media=group,request_timeout=240))
        return dict(sent=len(files))
    if command=="document":
        from aiogram.types import FSInputFile
        rate(request,"tg_pdf",0,30)
        r=views.records_for(request).filter(pk=data.get("id"),media_type="image_pdf").first()
        require(r and r.file_path and Path(r.file_path).is_file(),"Fayl eskirgan.")
        require(r.file_size<=settings.BOT_UPLOAD_LIMIT_MB*1024**2,"Fayl Telegram limitidan katta.")
        asyncio.run(bot_request("send_document",chat_id=tg.telegram_id,
            document=FSInputFile(r.file_path,filename=r.file_name),request_timeout=180))
        async_to_sync(repo.log_download)(tg,r.title,"","image_pdf",r.format_label,r.file_size)
        return dict(sent=True)
    if command=="send":
        from aiogram.types import FSInputFile
        from library import prepare, STORE
        rate(request,"tg_send",0,40)
        info=prepare(request,data)
        require(info["size"]<=settings.BOT_UPLOAD_LIMIT_MB*1024**2,"Telegram limiti oshdi. Yuklash havolasidan foydalaning.")
        path=STORE/info["id"]
        kind=dict(photo="photo",video="video",audio="audio").get(info["kind"],"document")
        if kind=="video" and info["mime"]!="video/mp4":
            kind="document"
        with path.open("rb") as file:
            key=repo.cache_key("mobile",kind,hashlib.file_digest(file,"sha256").hexdigest())
        cached=async_to_sync(repo.cached_file)(key)
        def deliver(value):
            return asyncio.run(bot_request("send_"+kind,chat_id=tg.telegram_id,**{kind:value},
                caption=info["name"],parse_mode=None,request_timeout=180))
        if cached:
            try:
                deliver(cached.file_id)
                return dict(sent=True)
            except Exception:
                async_to_sync(repo.forget_file)(key)
        message=deliver(FSInputFile(path,filename=info["name"]))
        obj=message.photo[-1] if kind=="photo" else getattr(message,kind)
        async_to_sync(repo.remember_file)(key,obj.file_id,kind,info["name"])
        return dict(sent=True)
    raise Problem("Amal mavjud emas.")

def site_premium(request,data):
    require(request.user.is_authenticated and (request.user.is_staff or request.user.is_superuser),
            "Sayt admini huquqi kerak.",403)
    days=int(data.get("days",0))
    require(0<=days<=3650)
    profile=UserProfile.objects.filter(user_id=data.get("user_id")).first()
    require(profile,"Foydalanuvchi topilmadi.",404)
    from datetime import timedelta
    profile.is_premium=data.get("is_premium") is True
    profile.premium_expires_at=timezone.now()+timedelta(days=days) if days and profile.is_premium else None
    profile.save(update_fields=["is_premium","premium_expires_at","updated_at"])
    return {"is_premium":profile.is_premium_active,"until":profile.premium_expires_at}

def bot_admin(request,data):
    admin=linked(request)
    require(admin and admin.is_admin, "Bot admini huquqi kerak.",403)
    action=data.get("action")
    if action=="list":
        rows=TelegramUser.objects.all()
        query=str(data.get("q","")).strip().lstrip("@")[:60]
        if query:
            rows=rows.filter(Q(username__icontains=query)|Q(full_name__icontains=query)|Q(telegram_id__icontains=query))
        return dict(stats=async_to_sync(repo.stats)(),users=[tg_info(t) for t in rows[:100]])
    if action=="limit":
        limit=views._parse_limit(data.get("limit"))
        require(limit is not None,"Limit 0 dan 1000 gacha bo‘lishi kerak.")
        return dict(limit=async_to_sync(repo.set_free_limit)(limit))
    if action=="broadcast":
        return broadcast(admin,data)
    if action=="progress":
        return cache.get(f"broadcast:{admin.pk}") or {"done":True,"error":"Hisobot eskirgan."}
    target=resolve(data.get("id",""))
    if not target and action=="premium" and data.get("create") is True and data.get("enabled") is True:
        raw=str(data.get("id",""))
        require(raw.isdigit() and 0<int(raw)<2**63 and int(raw) not in settings.BOT_ADMIN_IDS)
        require(0<=int(data.get("days",0))<=3650)
        target,_=TelegramUser.objects.get_or_create(telegram_id=int(raw))
    require(target and not target.is_admin,"Foydalanuvchi topilmadi yoki u bot admini.")
    if action=="premium":
        days=int(data.get("days",0))
        require(0<=days<=3650)
        if data.get("enabled") is True:
            changed=async_to_sync(repo.set_premium)(target.telegram_id,days or None)
            if data.get("notify") is True:
                period=timezone.localtime(changed.premium_expires_at).strftime("%d.%m.%Y gacha") if days else "muddatsiz"
                try:
                    asyncio.run(bot_request("send_message",chat_id=target.telegram_id,
                        text=f"NexusDown Premium faollashtirildi • {period}",parse_mode=None))
                except Exception:
                    return dict(ok=True,warning="Premium saqlandi. Bot xabarni yetkaza olmadi.")
        else:
            async_to_sync(repo.revoke_premium)(target.telegram_id)
    elif action=="ban":
        async_to_sync(repo.set_banned)(target.telegram_id,data.get("enabled") is True)
    else:
        raise Problem("Noma’lum amal.")
    return dict(ok=True)

def broadcast(admin,data):
    text=str(data.get("text","")).strip()
    mid=str(data.get("message_id","")).strip()
    require(data.get("confirm") is True and ((0<len(text)<=4096 and not mid) or
            (not text and mid.isdigit() and 0<int(mid)<2**31)), "Matn yoki o‘z chatingizdagi xabar ID sini kiriting.")
    targets=async_to_sync(repo.broadcast_targets)()
    key=f"broadcast:{admin.pk}"
    require(cache.add(key+":busy",True,3600),"Avvalgi tarqatish davom etmoqda.")
    status=dict(done=False,total=len(targets),sent=0,failed=0,blocked=0)
    cache.set(key,status,3600)
    async def run():
        from telegram_bot.bot.app import build_bot
        from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
        async with build_bot() as bot:
            for chat in targets:
                for attempt in range(2):
                    try:
                        if mid:
                            await bot.copy_message(chat,admin.telegram_id,int(mid))
                        else:
                            await bot.send_message(chat,text,parse_mode=None)
                        status["sent"]+=1
                    except TelegramForbiddenError:
                        await repo.mark_blocked([chat])
                        status["blocked"]+=1
                    except TelegramRetryAfter as exc:
                        if not attempt:
                            await asyncio.sleep(exc.retry_after+1)
                            continue
                        status["failed"]+=1
                    except Exception:
                        status["failed"]+=1
                    break
                cache.set(key,status,3600)
                await asyncio.sleep(.06)
    def work():
        try:
            asyncio.run(run())
        except Exception:
            status["failed"]=len(targets)-status["sent"]-status["blocked"]
        finally:
            status["done"]=True
            cache.set(key,status,3600)
            cache.delete(key+":busy")
    threading.Thread(target=work,daemon=True).start()
    return dict(started=True)
