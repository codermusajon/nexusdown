"""
Django settings for config project.
"""

from pathlib import Path
import os
import sys

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Automatically load .env file if present
env_file = BASE_DIR / '.env'
if env_file.exists():
    try:
        with open(env_file, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, val = line.split('=', 1)
                    key = key.strip()
                    val = val.strip().strip('"').strip("'")
                    if val:
                        # Real environment (e.g. platform-injected secrets) wins over .env
                        os.environ.setdefault(key, val)
    except Exception:
        pass

def env_bool(name, default):
    return os.environ.get(name, str(default)).strip().lower() in ('true', '1', 't', 'yes', 'on')


# Default to DEBUG=False so a forgotten env var never ships tracebacks to the public.
# Set DEBUG=True in .env for local development.
DEBUG = env_bool('DEBUG', False)

SECRET_KEY = os.environ.get('SECRET_KEY')
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = 'django-insecure-downloader-dev-key-change-in-production-only'
    else:
        raise ValueError("SECRET_KEY environment variable is required when DEBUG is False.")

allowed_hosts_env = os.environ.get('ALLOWED_HOSTS')
if allowed_hosts_env:
    ALLOWED_HOSTS = [h.strip() for h in allowed_hosts_env.split(',') if h.strip()]
elif DEBUG:
    ALLOWED_HOSTS = ['*']
else:
    ALLOWED_HOSTS = ['localhost', '127.0.0.1']


# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    
    # Third party apps
    'rest_framework',
    
    # Local apps
    'downloader',
    'telegram_bot',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

try:
    import re
    import django.utils.cache
    if not hasattr(django.utils.cache, 'cc_delim_re'):
        django.utils.cache.cc_delim_re = re.compile(r'\s*,\s*')
    from whitenoise.middleware import WhiteNoiseMiddleware
    MIDDLEWARE.insert(1, 'whitenoise.middleware.WhiteNoiseMiddleware')
except Exception:
    pass

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'
ASGI_APPLICATION = 'config.asgi.application'


# Database
# https://docs.djangoproject.com/en/5.0/ref/settings/#databases

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}


# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {
            'min_length': 6,
        }
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Tashkent'
USE_I18N = True
USE_TZ = True


# Static files (CSS, JavaScript, Images)
STATIC_URL = '/static/'
STATICFILES_DIRS = [
    BASE_DIR / 'downloader' / 'static',
]
STATIC_ROOT = BASE_DIR / 'staticfiles'

# Media files
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# Default primary key field type
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Custom Downloader Settings
DOWNLOADS_DIR = MEDIA_ROOT / 'downloads'
os.makedirs(DOWNLOADS_DIR, exist_ok=True)
# Server-side copies in DOWNLOADS_DIR are deleted after this many hours (disk quota is small on shared hosts).
DOWNLOAD_RETENTION_HOURS = float(os.environ.get('DOWNLOAD_RETENTION_HOURS', 24))
# Per-hour caps on the unauthenticated-friendly download/convert endpoints (per IP for guests, per user otherwise).
DOWNLOADS_PER_HOUR_GUEST = int(os.environ.get('DOWNLOADS_PER_HOUR_GUEST', 20))
DOWNLOADS_PER_HOUR_USER = int(os.environ.get('DOWNLOADS_PER_HOUR_USER', 60))
# Google Drive/Docs files are served through our own signed links (/g/<token>/) that expire after this long.
GDRIVE_LINK_MAX_AGE = int(os.environ.get('GDRIVE_LINK_MAX_AGE', 6 * 60 * 60))
GDRIVE_MAX_DOWNLOAD_MB = int(os.environ.get('GDRIVE_MAX_DOWNLOAD_MB', 300))
CONVERSIONS_PER_HOUR_GUEST =int(os.environ.get('CONVERSIONS_PER_HOUR_GUEST', 10))
CONVERSIONS_PER_HOUR_USER = int(os.environ.get('CONVERSIONS_PER_HOUR_USER', 30))

# Google Authentication Configuration
GOOGLE_CLIENT_ID = os.environ.get('GOOGLE_CLIENT_ID', '')
GOOGLE_CLIENT_SECRET = os.environ.get('GOOGLE_CLIENT_SECRET', '')

# Emails that are auto-promoted to staff/superuser/premium on login (comma-separated).
ADMIN_EMAILS = [e.strip() for e in os.environ.get('ADMIN_EMAILS', '').split(',') if e.strip()]

# Outbound TLS verification for yt-dlp/requests (see downloader/services.py).
SSL_VERIFY = env_bool('SSL_VERIFY', True)


# Email Configuration
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')

if EMAIL_HOST_USER and EMAIL_HOST_PASSWORD:
    EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
else:
    EMAIL_BACKEND = os.environ.get('EMAIL_BACKEND', 'django.core.mail.backends.console.EmailBackend')

EMAIL_HOST = os.environ.get('EMAIL_HOST', 'smtp.gmail.com')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', 587))
EMAIL_USE_TLS = os.environ.get('EMAIL_USE_TLS', 'True') == 'True'
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', f"NexusDown <{EMAIL_HOST_USER}>" if EMAIL_HOST_USER else 'NexusDown <noreply@nexusdown.com>')

# Public origin for links in emails (e.g. https://ismoiljon.pythonanywhere.com). When unset,
# the request host is used, which is only safe while ALLOWED_HOSTS has no '*'.
SITE_URL = os.environ.get('SITE_URL', '').rstrip('/')
PASSWORD_RESET_TIMEOUT = 60 * 60

# Security and Cookie Settings
SESSION_COOKIE_HTTPONLY = True
# Secure cookies default to on outside DEBUG; SECURE_COOKIES=false overrides for plain-HTTP staging.
SESSION_COOKIE_SECURE = env_bool('SECURE_COOKIES', not DEBUG)
CSRF_COOKIE_SECURE = env_bool('SECURE_COOKIES', not DEBUG)
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'
X_FRAME_OPTIONS = 'DENY'

if not DEBUG:
    # Behind a TLS-terminating proxy (Heroku/Railway/nginx) so Django knows the request was HTTPS.
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    # The test client speaks plain HTTP, so redirecting would turn every view test into a 301.
    SECURE_SSL_REDIRECT = env_bool('SECURE_SSL_REDIRECT', True) and 'test' not in sys.argv[1:2]
    SECURE_HSTS_SECONDS = int(os.environ.get('SECURE_HSTS_SECONDS', 60 * 60 * 24 * 30))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = False

CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.environ.get('CSRF_TRUSTED_ORIGINS', '').split(',') if o.strip()]

# Upload limits: image->PDF conversion accepts multiple files per request.
DATA_UPLOAD_MAX_MEMORY_SIZE = int(os.environ.get('DATA_UPLOAD_MAX_MEMORY_SIZE', 50 * 1024 * 1024))
DATA_UPLOAD_MAX_NUMBER_FILES = int(os.environ.get('DATA_UPLOAD_MAX_NUMBER_FILES', 100))


# Telegram bot (python manage.py runbot) - see telegram_bot/README.md
BOT_TOKEN = os.environ.get('BOT_TOKEN', '').strip()
# Telegram user ids allowed to use /stats, /premium, /setlimit, /broadcast (comma-separated).
BOT_ADMIN_IDS = {int(x) for x in os.environ.get('BOT_ADMIN_IDS', '').replace(' ', '').split(',') if x.lstrip('-').isdigit()}
# Optional self-hosted Bot API server (https://github.com/tdlib/telegram-bot-api). The public
# api.telegram.org lets bots upload at most 50 MB and download at most 20 MB; a local server lifts both to 2 GB.
TELEGRAM_API_SERVER = os.environ.get('TELEGRAM_API_SERVER', '').strip().rstrip('/')
BOT_UPLOAD_LIMIT_MB = int(os.environ.get('BOT_UPLOAD_LIMIT_MB', 2000 if TELEGRAM_API_SERVER else 50))
BOT_FILE_DOWNLOAD_LIMIT_MB = int(os.environ.get('BOT_FILE_DOWNLOAD_LIMIT_MB', 2000 if TELEGRAM_API_SERVER else 20))
# Downloads/conversions running at the same time across all users (shared hosting has little CPU).
BOT_MAX_JOBS = int(os.environ.get('BOT_MAX_JOBS', 3))
BOT_SHAZAM_PER_HOUR = int(os.environ.get('BOT_SHAZAM_PER_HOUR', 30))
BOT_SUPPORT_USERNAME = os.environ.get('BOT_SUPPORT_USERNAME', '@coder_ismoil')
BOT_WORK_DIR = DOWNLOADS_DIR / 'bot'
# Browser download links for what the bot fetched (all formats, including files too big for Telegram).
# BOT_LINK_DIR must be a folder the web server serves directly as BOT_LINK_BASE_URL. Empty = links off.
BOT_LINK_DIR = os.environ.get('BOT_LINK_DIR', '').strip()
BOT_LINK_BASE_URL = os.environ.get('BOT_LINK_BASE_URL', '').strip().rstrip('/')
BOT_LINK_HOURS = int(os.environ.get('BOT_LINK_HOURS', 12))
BOT_LINK_MAX_MB = int(os.environ.get('BOT_LINK_MAX_MB', 2000))


