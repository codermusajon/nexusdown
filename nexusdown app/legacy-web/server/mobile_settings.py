from config.settings import *
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
ROOT_URLCONF = "mobile_urls"
MIDDLEWARE = [*MIDDLEWARE, "mobile_urls.GuestNamespace"]
# Only serve mobile artifacts through explicit endpoints.
MOBILE_DIR = APP / "runtime"
MOBILE_DIR.mkdir(exist_ok=True)
FILE_UPLOAD_TEMP_DIR = str(MOBILE_DIR)
DOWNLOADS_DIR = MOBILE_DIR / "conversions"
DOWNLOADS_DIR.mkdir(exist_ok=True)
WHITENOISE_USE_FINDERS = True
if not STATIC_ROOT.is_dir():
    STATIC_ROOT = MOBILE_DIR / "static"
    STATIC_ROOT.mkdir(exist_ok=True)
DEBUG = False
if os.getenv("NEXUS_TEST") == "1":
    DATABASES = {"default": {"ENGINE":"django.db.backends.sqlite3","NAME":MOBILE_DIR/"test.sqlite3"}}
    EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    DOWNLOADS_DIR = MOBILE_DIR / "test-files"
    DOWNLOADS_DIR.mkdir(exist_ok=True)
    BOT_TOKEN = ""
    BOT_ADMIN_IDS = {998001}
    ADMIN_EMAILS = []
    BOT_LINK_DIR = BOT_LINK_BASE_URL = ""
    SECURE_COOKIES = SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = SECURE_SSL_REDIRECT = False
    ALLOWED_HOSTS = ["testserver","127.0.0.1","localhost"]
