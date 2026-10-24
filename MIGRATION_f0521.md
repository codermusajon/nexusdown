# NexusDown -> f0521.xyz migration

Status when written: `f0521.xyz` has **no DNS records** (does not resolve). The target host ("fhost") is not yet identified.

## 1. Copy data from PythonAnywhere (Bash console there)
```bash
cd ~/nexusdown-main
tar czf ~/nexusdown-data.tgz db.sqlite3 cookies.txt .env media/   # download via Files tab
```
`db.sqlite3`, `cookies.txt` and `.env` are git-ignored, so they must be copied by hand. Never commit them.

## 2. New host: code + env
```bash
git clone https://github.com/codermusajon/nexusdown.git && cd nexusdown
python3.13 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
# restore db.sqlite3, cookies.txt, media/ from the archive, then create .env:
```
`.env` (generate a NEW `SECRET_KEY`; keep the Google/email values from the old `.env`):
```
DEBUG=False
SECRET_KEY=<long random>
ALLOWED_HOSTS=f0521.xyz,www.f0521.xyz
SITE_URL=https://f0521.xyz
CSRF_TRUSTED_ORIGINS=https://f0521.xyz,https://www.f0521.xyz
GOOGLE_CLIENT_ID=...
GOOGLE_CLIENT_SECRET=...
EMAIL_HOST_USER=...
EMAIL_HOST_PASSWORD=...
```
Then: `python manage.py migrate && python manage.py collectstatic --noinput`.
Run with `gunicorn config.wsgi:application` (WhiteNoise serves static files).

## 3. DNS (at the domain registrar)
- `A  f0521.xyz   -> <new server IP>` (and `www` A/CNAME), then enable HTTPS (Let's Encrypt / host panel).

## 4. Google OAuth (console.cloud.google.com -> Credentials -> your OAuth client)
Add **Authorized JavaScript origins**: `https://f0521.xyz`; **Authorized redirect URIs**: `https://f0521.xyz/login/`. Without this Google login fails with `redirect_uri_mismatch`.

## 5. Reverse proxy must be configured correctly (security)
- Send `X-Forwarded-Proto: https` (Django trusts it for HTTPS redirect / secure cookies).
- `downloader/views.py:get_client_ip` **trusts `X-Real-IP` first**. nginx must *overwrite* it: `proxy_set_header X-Real-IP $remote_addr;` — otherwise visitors can spoof it and bypass the guest download quota / login lockout.
- Allow large uploads (image->PDF): `client_max_body_size 50m;`.

## 6. Outbound internet
`services.py` routes YouTube through `youtubei.googleapis.com` (PythonAnywhere free-tier workaround); this works on any host. Install `ffmpeg` on the new server if not present.

## 7. Cutover
Test on `https://f0521.xyz`, then (optional) make the PythonAnywhere site redirect or leave it. Future updates: `RESTART_CMD="<restart command>" bash deploy.sh`.

## fhost.uz specifics (checked on fhost.uz, 2026-10-24)
- fhost.uz sells **shared NVMe hosting** with a custom "PrimePanel" (panel.fhost.uz). Python is advertised, but SSH and a "Setup Python App" tool are **not documented** — ask support (Telegram @fhostuz, +998 91 889 95 58) before buying: *"Python 3.13 Django (WSGI), SSH, ffmpeg, long-running processes, outbound internet?"*
- Their VPS/VDS is sold separately at **uzhost.cloud** (root access) — the section 2-6 steps above apply there as-is.
- **Resource risk:** NexusDown runs yt-dlp + ffmpeg + image->PDF. Cheap plans give 128-512 MB RAM and 10-25% CPU, and shared hosts usually kill long requests/processes. Realistic minimum is NVME-5GB or bigger (512 MB+ RAM, 5 GB for `media/downloads`), and a VPS is the safer choice.
- Shared hosts have no `gunicorn`/`systemd`; the app runs via Passenger/WSGI. If support confirms it, point the app's WSGI entry at `config.wsgi:application` and set the env vars from section 2 in the panel. `RESTART_CMD` for `deploy.sh` is then typically `touch tmp/restart.txt`.
