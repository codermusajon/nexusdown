import secrets
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from django.db.models import F
from downloader import views
from downloader.models import DailySearchTracker, SiteSettings
from telegram_bot.models import TelegramUser

class Problem(Exception):
    def __init__(self, text, status=400):
        self.status = status
        super().__init__(text)

def require(ok, text="So‘rovni tekshiring.", status=400):
    if not ok:
        raise Problem(text, status)

def rate(request, scope, guest, user):
    require(not views._throttled(request, "mobile_"+scope, guest, user),
            "So‘rovlar ko‘payib ketdi. Birozdan keyin qayta urining.", 429)

def linked(request):
    key = request.session.get("mobile_tg")
    if not key or not request.user.is_authenticated or key["uid"] != request.user.pk:
        return None
    return TelegramUser.objects.filter(telegram_id=key["tg"], is_banned=False).first()

def quota(request):
    tg = linked(request)
    if tg and request.session.get("use_tg"):
        tracker, _ = DailySearchTracker.objects.get_or_create(identifier=tg.quota_identifier, date=timezone.localdate())
        premium = tg.is_premium_active
        limit = None if premium else SiteSettings.load().free_daily_limit
    else:
        info = views.get_daily_search_status(request)
        premium, limit, tracker = info["is_premium"], info["limit"], info["tracker"]
    return dict(is_premium=premium, max_searches=limit, searches_today=tracker.search_count), tracker

def allow_search(request):
    info, tracker = quota(request)
    limit = info["max_searches"]
    require(limit is None or tracker.search_count < limit, "Bugungi qidiruv limiti tugadi. Hisob va Premium bo‘limini tekshiring.", 403)
    def consume():
        rows = DailySearchTracker.objects.filter(pk=tracker.pk)
        if limit is not None:
            rows = rows.filter(search_count__lt=limit)
        require(rows.update(search_count=F("search_count")+1), "Bugungi limit tugadi.", 403)
    return info["is_premium"], consume

def identity(request):
    if not request.session.get("device_key"):
        request.session["device_key"] = secrets.token_urlsafe(24)
    return f"{request.user.pk}:{request.session['device_key']}"

def keep(request, obj, seconds=1800):
    token = secrets.token_urlsafe(24)
    cache.set("mobile:"+token, (identity(request), obj), seconds)
    return token

def recall(request, token):
    entry = cache.get("mobile:"+str(token)[:64])
    require(entry and entry[0]==identity(request), "Natija eskirgan. Qayta qidiring.", 410)
    return entry[1]
