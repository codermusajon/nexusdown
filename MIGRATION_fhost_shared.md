# NexusDown on fhost.uz shared hosting (f0521.xyz)

fhost.uz sells shared NVMe hosting with "PrimePanel" (panel.fhost.uz). Python is advertised, but SSH / "Setup Python App" are not documented. Settle section 1 **before paying**. The generic steps (data copy, `.env`, DNS, Google OAuth) are in `MIGRATION_f0521.md`.

## 1. Questions for fhost support (Telegram @fhostuz, +998 91 889 95 58)
1. Which Python versions can I run? Do you have **3.12 or newer** (Django 6 needs >= 3.12)?
2. How do I deploy a Django (WSGI) app — Passenger / "Python App" in PrimePanel? Which file is the entry point (`passenger_wsgi.py`)? How do I restart it?
3. Do I get **SSH** (or a panel terminal) so I can run `pip install`, `manage.py migrate`, `collectstatic`?
4. Can I `pip install -r requirements.txt` (yt-dlp, Pillow, img2pdf, google-auth)? Is outbound internet open (YouTube/Instagram/googlevideo.com), or is there an allowlist?
5. Is **ffmpeg** installed? (Needed to merge 1080p+ video and audio.) If not, can I upload a static ffmpeg binary and run it?
6. Limits: max request time, max memory per process, process count, "CPU 25%/RAM 512 MB" — are processes killed when exceeded? Can background threads / subprocesses run?
7. Can I attach the external domain **f0521.xyz** (point A record at your IP, or change nameservers), and is the free SSL issued for it?
8. Disk: is the quota enough for `media/downloads` (files are purged after 24 h)?

If answers to 1-5 are not all "yes", choose a VPS (uzhost.cloud) instead — see `MIGRATION_f0521.md`.

## 2. Pick a plan
yt-dlp + ffmpeg need memory. Start from **NVME-5GB or bigger** (512 MB RAM, 5 GB). The 128-256 MB plans will likely OOM on video merges.

## 3. Deploy (adapt to what support says)
1. Upload the code (git clone over SSH, or upload a ZIP of the repo via File Manager/FTP). Do **not** upload `.venv`.
2. Create the Python app in PrimePanel: Python >= 3.12, app root = project folder, entry file `passenger_wsgi.py`, application object `application`.
3. Install deps: `pip install -r requirements.txt` (in the app's virtualenv).
4. Upload `db.sqlite3`, `cookies.txt`, `media/` from PythonAnywhere (see `MIGRATION_f0521.md` section 1) and create `.env` in the project root. `settings.py` loads it automatically, so no panel env vars are required. `chmod 600 .env`.
5. `python manage.py migrate && python manage.py collectstatic --noinput`.
6. If ffmpeg is missing, upload a static build and put its full path in `.env` as `FFMPEG_PATH=/home/<user>/bin/ffmpeg` (supported by `services.py`) and `chmod +x` it.
7. Restart the app (usually `touch tmp/restart.txt` in the app root).
8. Periodic cleanup of old downloads: add a cron job in the panel: `python manage.py cleanup_downloads` every hour (the command already exists).

## 4. Domain + HTTPS
Registrar: `A f0521.xyz -> <fhost IP shown in panel>` (and `www`). Add the domain in PrimePanel, issue the free SSL, then verify `https://f0521.xyz`.
`SECURE_SSL_REDIRECT` is on by default when `DEBUG=False`; if the host terminates TLS without sending `X-Forwarded-Proto`, you'll get a redirect loop — set `SECURE_SSL_REDIRECT=false` in `.env` and let the panel force HTTPS instead.

## 5. Shared-host security note
`get_client_ip` trusts `X-Real-IP` first (`downloader/views.py:175`). Ask support whether their proxy overwrites it; if not, guests can spoof it to bypass the download quota and login lockout.

## 6. Google OAuth
Add `https://f0521.xyz` (origin) and `https://f0521.xyz/login/` (redirect URI) to the OAuth client, else login fails with `redirect_uri_mismatch`.
