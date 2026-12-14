"""Self-contained mobile integration suite. Network services are replaced with fixtures."""
import os,sys,unittest,re,io,zipfile,wave,shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch,AsyncMock
from types import SimpleNamespace

root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/"server"),str(root.parent)]
os.environ.update(DJANGO_SETTINGS_MODULE="mobile_settings",NEXUS_TEST="1")
import django
from django.conf import settings
settings.DATABASES["default"]["NAME"]=":memory:"
django.setup()
from django.core.cache import cache
from django.core.management import call_command
from django.contrib.auth.models import User
from django.test import Client,override_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from downloader.models import DownloadRecord,SiteSettings
from telegram_bot.models import TelegramUser
from telegram_bot.bot import media
from PIL import Image
import library
import accounts

call_command("migrate",verbosity=0)
def wav():
    buf=io.BytesIO()
    with wave.open(buf,"wb") as f:
        f.setparams((1,2,16000,0,"NONE","NONE"))
        f.writeframes(b"\0\0"*32000)
    return buf.getvalue()

class Mobile(unittest.TestCase):
    def setUp(self):
        cache.clear()
        self.folder=TemporaryDirectory(dir=root/"runtime")
        self.addCleanup(self.folder.cleanup)
        library.STORE=Path(self.folder.name)
        self.conf=override_settings(DOWNLOADS_DIR=library.STORE, BOT_TOKEN="fake-no-network",
            GOOGLE_CLIENT_ID="mobile-test", BOT_ADMIN_IDS={998001})
        self.conf.enable()
        self.addCleanup(self.conf.disable)
        self.c=Client(enforce_csrf_checks=True,REMOTE_ADDR="192.0.2."+str(list(unittest.defaultTestLoader.getTestCaseNames(Mobile)).index(self._testMethodName)+1))
        self.assertEqual(self.c.get("/mobile/me/").status_code,200)

    def post(self,route,data,code=200,file=False):
        response=self.c.post("/"+route+"/",data,HTTP_X_CSRFTOKEN=self.c.cookies["csrftoken"].value,
            **({} if file else {"content_type":"application/json"}))
        self.assertEqual(response.status_code,code,response.content[:400])
        return response.json()

    def test_formats(self):
        def image(i):
            out=io.BytesIO()
            Image.new("RGB",(45,75),"green").save(out,format="PNG")
            return SimpleUploadedFile(f"test{i}.png",out.getvalue(),content_type="image/png")
        for fmt in ("pdf","jpg","png","webp"):
            for mode in ("single_pdf","zip"):
                a=self.post("api/convert-images",dict(images=[image(1),image(2)] if mode=="zip" else [image(1)],
                    target_format=fmt,rotations="[90,180]",page_size="fit",orientation="landscape",margin="0",
                    quality="75",page_numbers="true",output_mode=mode),file=True)
                res=self.c.get(a["download_url"])
                self.assertTrue(res.streaming)
                body=b"".join(res.streaming_content)
                res.close()
                if mode=="zip":
                    with zipfile.ZipFile(io.BytesIO(body)) as z:
                        self.assertEqual(len(z.namelist()),2)
                        body=z.read(z.namelist()[0])
                if fmt=="pdf":self.assertTrue(body.startswith(b"%PDF"))
                else:self.assertEqual(Image.open(io.BytesIO(body)).size,(75,45))
        self.assertEqual(len(self.c.get("/api/history/").json()["history"]),8)

    @patch("library.views.is_safe_public_url",return_value=True)
    @patch("library.services.YtDlpService.inspect_url")
    def test_video(self,inspect,safe):
        inspect.return_value=dict(status="success",title="Film",video_formats=[
            dict(height=2160,ext="mp4",label="4K",download_url="https://example.com/4k"),
            dict(height=720,ext="mp4",label="720p",download_url="https://example.com/720")],audio_url="https://example.com/audio")
        r=self.post("mobile/inspect",dict(url="https://example.com/film"))
        self.assertTrue(r["cards"][0]["locked"])
        self.assertFalse(r["cards"][0]["link"])
        self.post("mobile/prepare",dict(token=r["token"],index=0),403)
        self.assertEqual(r["best"],1)
        def movie(source,opt,work,*args):
            video=Path(work)/"movie.mp4"
            video.write_bytes(b"123456789")
            return str(video)
        with patch.object(media,"download_video",side_effect=movie) as dl:
            body=dict(token=r["token"],index=1)
            info=self.post("mobile/prepare",body)
            self.assertEqual(info,self.post("mobile/prepare",body))
            dl.assert_called_once()
        for header,expected in [("bytes=2-4",b"345"),("bytes=-2",b"89"),("bytes=3-",b"456789")]:
            response=self.c.get(info["path"],HTTP_RANGE=header)
            self.assertEqual(response.status_code,206)
            self.assertEqual(b"".join(response.streaming_content),expected)
            response.close()
        self.assertEqual(self.c.get(info["path"],HTTP_RANGE="bytes=12-").status_code,416)
        self.assertEqual(Client().get(info["path"]).status_code,200)
        cache.delete("file:"+info["id"])
        self.assertEqual(self.c.get(info["path"]).status_code,404)

    def test_song(self):
        data=dict(title="Audio",uploader="Artist",url="https://example.com/song",duration=17,id="demo")
        with patch.object(media,"search_youtube",return_value=[data]):
            result=self.post("mobile/search",{"q":"Demo"})
        def local_source(url,fmt,audio,folder,**kwargs):
            (Path(folder)/"music.wav").write_bytes(wav())
        with patch.object(media.YtDlpService,"download_media",side_effect=local_source):
            file=self.post("mobile/prepare",dict(token=result["results"][0]["token"],index="mp3"))
        self.assertEqual(file["mime"],"audio/mpeg")
        raw=(library.STORE/file["id"]).read_bytes()
        self.assertTrue(raw.startswith(b"ID3"))
        self.assertGreater(len(raw),20000)
        with patch("telegram_bot.bot.shazam.SongRecognizer.recognize_bytes",new_callable=AsyncMock,
                   return_value={"title":"Example"}) as recognize:
            reply=self.post("mobile/recognize",{"clip":SimpleUploadedFile("voice.wav",wav())},file=True)
            self.assertEqual(reply["track"]["title"],"Example")
            self.assertTrue(recognize.await_args.args[0].startswith(b"RIFF"))

    def test_google(self):
        with patch("downloader.views.verify_google_id_token",return_value={"email_verified":True,"email":"testgoogle@example.test"}):
            code=self.post("mobile/google",{"credential":"dummy"})["code"]
            token=self.post("mobile/google",{"code":code})
            self.post("mobile/google",{"code":code},400)
            self.post("api/auth/google",token)
            self.assertEqual(self.c.get("/mobile/me/").json()["user"]["email"],"testgoogle@example.test")

    def test_telegram_admin(self):
        self.post("mobile/bot-admin",{"action":"list"},403)
        self.post("mobile/telegram",{"action":"start","id":"998001"},403)
        u=User.objects.create_user(username="tester",password="password")
        self.post("api/auth/login",{"login_id":u.username,"password":"password"})
        self.post("api/admin/limits",{"free_daily_limit":10},403)
        TelegramUser.objects.create(telegram_id=998001,username="testadmin")
        target=TelegramUser.objects.create(telegram_id=998002,username="guest")
        DownloadRecord.objects.create(guest_id="tg_998001",title="tg-only",status="completed")
        self.assertFalse(Client().get("/api/history/",HTTP_X_USER_ID="tg_998001").json()["history"])
        with patch.object(accounts,"bot_request",new_callable=AsyncMock) as fake:
            self.post("mobile/telegram",{"action":"start","id":"testadmin"})
            code=re.search(r"\b\d{6}\b",fake.await_args.kwargs["text"])[0]
            self.post("mobile/telegram",{"action":"verify","code":"invalid"},400)
            me=self.post("mobile/telegram",{"action":"verify","code":code})
            self.assertTrue(me["telegram"]["admin"] and me["quota"]["is_premium"])
            self.post("mobile/telegram",{"action":"verify","code":code},400)
        self.assertEqual(self.post("mobile/telegram",{"action":"history"})["history"][0]["title"],"tg-only")
        self.assertGreaterEqual(self.post("mobile/bot-admin",{"action":"list"})["stats"]["users"],2)
        self.post("mobile/bot-admin",dict(action="premium",id=998002,enabled=True,days=30))
        self.post("mobile/bot-admin",dict(action="ban",id=998002,enabled=True))
        self.post("mobile/bot-admin",dict(action="premium",id="998003",enabled=True,create=True,days=0))
        self.assertTrue(TelegramUser.objects.get(telegram_id=998003).is_premium_active)
        self.post("mobile/site-premium",{"user_id":u.id,"is_premium":True},403)
        target.refresh_from_db()
        self.assertTrue(target.is_banned and target.is_premium_active)
        self.post("mobile/bot-admin",dict(action="broadcast",text="test"),400)
        self.post("mobile/telegram",dict(action="unlink"))
        self.post("mobile/bot-admin",dict(action="list"),403)

    def test_email_and_reset(self):
        from django.contrib.auth.tokens import default_token_generator
        from django.utils.http import urlsafe_base64_encode
        from downloader.models import EmailVerificationCode
        data=dict(email="qa@example.test",username="qa_mobile",password="Example_42")
        with patch("downloader.views.EmailMultiAlternatives.send",return_value=1):
            self.post("api/auth/register/send-code",data)
            self.post("api/auth/register/send-code",data,400)
            code=EmailVerificationCode.objects.get(email=data["email"]).code
            self.post("api/auth/register/verify",dict(email=data["email"],code=code),201)
        user=User.objects.get(username=data["username"])
        self.post("api/auth/logout",{})
        token=default_token_generator.make_token(user)
        d=dict(uid=urlsafe_base64_encode(str(user.pk).encode()),token=token,password="Updated-42")
        self.post("api/auth/password-reset/confirm",d)
        self.post("api/auth/password-reset/confirm",d,400)
        self.post("api/auth/login",dict(login_id=user.username,password=d["password"]))

    def test_site_admin(self):
        u=User.objects.create_user(username="admin",is_staff=True)
        self.c.force_login(u)
        self.post("mobile/bot-admin",{"action":"list"},403)
        self.post("mobile/site-premium",{"user_id":u.id,"is_premium":True,"days":30})
        self.assertTrue(self.c.get("/mobile/me/").json()["user"]["until"])
        self.post("mobile/site-premium",{"user_id":u.id,"is_premium":True,"days":0})
        self.assertIsNone(self.c.get("/mobile/me/").json()["user"]["until"])
        self.assertTrue(self.c.get("/mobile/me/").json()["quota"]["is_premium"])
        self.post("mobile/site-premium",{"user_id":u.id,"is_premium":False})
        self.assertFalse(self.c.get("/mobile/me/").json()["quota"]["is_premium"])
        self.post("api/admin/limits",dict(guest_daily_limit=2,free_daily_limit=10))
        self.assertIn("users",self.c.get("/api/admin/users/").json())
        self.assertIn("history",self.c.get("/api/admin/history/").json())
if __name__=="__main__":unittest.main(verbosity=2)
