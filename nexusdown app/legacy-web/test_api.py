"""Exercise mobile API contracts without touching the user's database or files."""
import os
import sys
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root.parent))
os.environ.update(DJANGO_SETTINGS_MODULE="config.settings", SECURE_SSL_REDIRECT="false",
                  SECURE_COOKIES="false", ALLOWED_HOSTS="127.0.0.1")
import django
from django.conf import settings

settings.DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
settings.CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
django.setup()
from django.core.management import call_command
from django.contrib.auth import get_user_model
from django.test import Client, override_settings
from PIL import Image

call_command("migrate", verbosity=0)
c = Client(enforce_csrf_checks=True, HTTP_HOST="127.0.0.1", HTTP_X_USER_ID="usr_mobile_test")
def post(path, **fields):
    result = c.post("/api/"+path+"/", fields, content_type="application/json",
                    HTTP_X_CSRFTOKEN=c.cookies["csrftoken"].value)
    assert result.status_code < 300, (path, result.status_code, result.content[:200])
    return result.json()

with TemporaryDirectory(dir=root) as tmp, override_settings(DOWNLOADS_DIR=Path(tmp)):
    assert c.get("/").status_code == 200
    assert not c.get("/api/auth/me/").json()["is_authenticated"]
    with patch("downloader.views.is_safe_public_url",return_value=True), patch(
        "downloader.views.YtDlpService.inspect_url",return_value={
            "title":"Test", "video_formats":[{"height":2160},{"height":720}]}):
        data=post("inspect",url="https://example.org/video")
        assert data["video_formats"][0]["is_locked"]
    record=c.get("/api/history/").json()["history"][0]
    post("history/delete",id=record["id"])
    image=BytesIO()
    Image.new("RGB",(100,100),"blue").save(image,"PNG")
    image.name="image1.jpg"
    image.seek(0)
    res=c.post("/api/convert-images/",{"images":image,"target_format":"pdf","output_mode":"single_pdf"},
               HTTP_X_CSRFTOKEN=c.cookies["csrftoken"].value)
    assert res.status_code==200,res.content[:300]
    file=c.get(res.json()["download_url"])
    assert b"".join(file.streaming_content).startswith(b"%PDF")
    file.close()
    post("history/clear")
    get_user_model().objects.create_user(username="mobile",password="mobile-test-pass")
    post("auth/login",login_id="mobile",password="mobile-test-pass")
    assert c.get("/api/auth/me/").json()["is_authenticated"]
    post("auth/logout")
    assert not c.get("/api/auth/me/").json()["is_authenticated"]
print("PASS - guest, mocked media, history, conversion, download, login, logout")
