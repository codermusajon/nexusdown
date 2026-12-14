import json
import secrets
from django.conf import settings
from django.http import JsonResponse, FileResponse, Http404
from django.urls import path, re_path, include
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from downloader import views
from common import Problem, require
import accounts
import library

class GuestNamespace:
    """Browser guest ids must never select Telegram history."""
    def __init__(self,get_response):
        self.next=get_response

    def __call__(self,request):
        for mapping,key in ((request.META,"HTTP_X_USER_ID"),(request.COOKIES,"user_unique_id")):
            if str(mapping.get(key,"")).strip().lower().startswith("tg_"):
                mapping.pop(key,None)
        return self.next(request)

def ui(request,asset="index.html"):
    root=settings.APP/"src/main/assets/ui"
    if asset not in ("index.html","app.css","app.js","icons.js","account.js","library.js","images.js"):
        raise Http404
    return FileResponse((root/asset).open("rb"),content_type="text/"+{"html":"html","css":"css","js":"javascript"}[asset.split(".")[-1]]+"; charset=utf-8")

actions={"inspect":library.inspect,"search":library.search,"prepare":library.prepare,
         "recognize":library.recognize,"telegram":accounts.telegram,"bot-admin":accounts.bot_admin,
         "google":accounts.google,"site-premium":accounts.site_premium}

@ensure_csrf_cookie
@never_cache
@require_http_methods(["GET","POST"])
def api(request,action):
    try:
        if action=="me":
            new_id=None
            if not views.get_guest_id(request):
                new_id="usr_"+secrets.token_hex(20)
                request.COOKIES["user_unique_id"]=new_id
            response=JsonResponse(accounts.account(request))
            if new_id:
                response.set_cookie("user_unique_id",new_id,max_age=31536000,httponly=True,
                                    secure=request.is_secure(),samesite="Lax")
            return response
        require(request.method=="POST" and action in actions,"Amal topilmadi.",404)
        data=json.loads(request.body or b"{}") if request.content_type=="application/json" else request.POST
        require(isinstance(data,dict))
        return JsonResponse(actions[action](request,data))
    except Problem as e:
        return JsonResponse({"error":str(e)},status=e.status)
    except library.media.TooLarge:
        return JsonResponse({"error":"Fayl juda katta. Pastroq sifatni tanlang."},status=413)
    except (ValueError,TypeError,KeyError):
        return JsonResponse({"error":"Yuborilgan ma’lumotni tekshiring."},status=400)
    except Exception as e:
        # Do not expose third-party API tokens, raw requests, local paths or signed URLs.
        print("NexusDown",action,type(e).__name__,flush=True)
        return JsonResponse({"error":"Xizmat javob bermadi. Ulanish, manba yoki tanlangan formatni tekshiring."},status=502)

urlpatterns=[
    path("mobile/ui/",ui),
    path("mobile/ui/<str:asset>",ui),
    path("mobile/google-login/",accounts.google_page),
    re_path(r"^mobile/file/(?P<fid>[\w-]{43})/$",library.stream),
    path("mobile/<str:action>/",api),
    path("",include("config.urls")),
]
