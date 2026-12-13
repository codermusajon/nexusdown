"""Blocking download / ffmpeg helpers for the bot. Handlers call them through
asyncio.to_thread so the event loop keeps serving other users meanwhile.

Media extraction reuses the website's services (YtDlpService, GoogleDriveService,
ImageConverterService) so both front-ends behave the same."""

import io
import os
import re
import shutil
import subprocess
import tempfile
import uuid
import wave
from urllib.parse import parse_qs, unquote, urlparse

import yt_dlp
from django.conf import settings
from PIL import Image

from downloader import services
from downloader.services import ImageConverterService, YtDlpService
from downloader.views import is_safe_public_url, safe_stream_get

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
URL_RE = re.compile(r'https?://[^\s<>"\'«»]+', re.IGNORECASE)
PHOTO_EXTS = {'jpg', 'jpeg', 'png', 'webp', 'heic'}
# Formats whose download_url is a plain file (TikTok/Instagram fallbacks, photos), not a yt-dlp format id.
DIRECT_FORMAT_IDS = {'tiktok_hd', 'ig_fallback_video', 'ig_fallback_photo', 'ig_mobile_video',
                     'ig_mobile_photo', 'photo_hq', 'photo_default'}
MEDIA_EXTS = {'.mp4', '.mkv', '.webm', '.mov', '.m4a', '.mp3', '.opus', '.ogg', '.aac', '.wav', '.flac',
              '.jpg', '.jpeg', '.png', '.webp', '.gif', '.pdf'}
MAX_SEARCH_DURATION = 20 * 60  # skip hour-long mixes in music search


class DownloadError(Exception):
    pass


class TooLarge(DownloadError):
    def __init__(self, size_bytes):
        super().__init__(f"File too large: {size_bytes} bytes")
        self.size_bytes = size_bytes

    @property
    def size_mb(self):
        return round(self.size_bytes / (1024 * 1024), 1)


# --- URLs ----------------------------------------------------------------------------

def extract_url(text):
    """First http(s) URL in a message, without trailing punctuation."""
    if not text:
        return None
    match = URL_RE.search(text)
    if not match:
        return None
    return match.group(0).rstrip('.,;:!?)]}\'"')


def normalize_url(url):
    """Drop YouTube playlist context so a watch link downloads one video, not the whole list."""
    try:
        parsed = urlparse(url)
    except ValueError:
        return url
    host = (parsed.hostname or '').lower()
    if host in ('youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com') and parsed.path == '/watch':
        video_id = (parse_qs(parsed.query).get('v') or [''])[0]
        if re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id):
            return f'https://www.youtube.com/watch?v={video_id}'
    if host == 'youtu.be':
        video_id = parsed.path.strip('/').split('/')[0]
        if re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id):
            return f'https://www.youtube.com/watch?v={video_id}'
    return url


def is_safe_url(url):
    return is_safe_public_url(url)


# --- work directories ----------------------------------------------------------------

def new_workdir():
    os.makedirs(settings.BOT_WORK_DIR, exist_ok=True)
    return tempfile.mkdtemp(prefix='job_', dir=settings.BOT_WORK_DIR)


def remove_workdir(path):
    if path:
        shutil.rmtree(path, ignore_errors=True)


def _largest_file(directory):
    best, best_size = None, -1
    for name in os.listdir(directory):
        path = os.path.join(directory, name)
        if not os.path.isfile(path) or name.endswith(('.part', '.ytdl', '.temp')):
            continue
        if os.path.splitext(name)[1].lower() not in MEDIA_EXTS:
            continue
        size = os.path.getsize(path)
        if size > best_size:
            best, best_size = path, size
    return best


def safe_filename(name, default='nexusdown'):
    name = re.sub(r'[\\/:*?"<>|\r\n\t]+', ' ', name or '').strip(' .')
    return (name[:80].strip() or default)


# --- options -------------------------------------------------------------------------

def build_options(result, is_premium, limit_bytes):
    """Flatten an inspect_url() result into the buttons the bot offers."""
    options = []
    for f in result.get('files') or []:
        size = int((f.get('filesize_mb') or 0) * 1024 * 1024)
        options.append({
            'kind': 'file', 'label': f.get('label') or 'Fayl', 'url': f.get('download_url'),
            'filename': f.get('filename'), 'ext': f.get('ext') or '', 'size': size,
            'height': 0, 'item': None, 'locked': False, 'too_big': bool(size and size > limit_bytes),
            'direct': True, 'format_id': f.get('format_id'),
        })
    for f in result.get('video_formats') or []:
        ext = (f.get('ext') or '').lower()
        format_id = str(f.get('format_id') or '')
        label = f.get('label') or ''
        is_photo = ext in PHOTO_EXTS or format_id.startswith('photo') or format_id.endswith('_photo')
        item = re.search(r'#(\d+)', label)
        size = int(f.get('filesize') or (f.get('filesize_mb') or 0) * 1024 * 1024)
        height = int(f.get('height') or 0)
        options.append({
            'kind': 'photo' if is_photo else 'video', 'label': label, 'url': f.get('download_url'),
            'filename': None, 'ext': ext or ('jpg' if is_photo else 'mp4'), 'size': size, 'height': height,
            'item': int(item.group(1)) if item else None,
            'locked': not is_premium and not is_photo and height > 1080,
            'too_big': bool(size and size > limit_bytes),
            'direct': is_photo or format_id in DIRECT_FORMAT_IDS or bool(item),
            'format_id': format_id, 'has_audio': f.get('has_audio'),
        })
    return options


def carousel_items(options):
    """For posts with several items (#1, #2...), the one option to send per item: video beats photo."""
    best = {}
    for opt in options:
        if opt['item'] is None or opt['locked']:
            continue
        current = best.get(opt['item'])
        rank = (opt['kind'] == 'video', opt['height'])
        if current is None or rank > (current['kind'] == 'video', current['height']):
            best[opt['item']] = opt
    return [best[k] for k in sorted(best)]


def uses_direct_audio(result):
    """TikTok/Instagram fallback results only have plain file URLs; yt-dlp can't fetch those sites from here."""
    return any(str(f.get('format_id') or '') in DIRECT_FORMAT_IDS for f in result.get('video_formats') or [])


def human_size(size_bytes):
    return f"{size_bytes / (1024 * 1024):.1f} MB" if size_bytes else ''


# --- downloads -----------------------------------------------------------------------

def _filename_from_response(resp, url, fallback_ext):
    disposition = resp.headers.get('Content-Disposition', '')
    m = re.search(r"filename\*=(?:UTF-8|utf-8)''([^;]+)", disposition) or re.search(r'filename=["\']?([^"\';]+)', disposition)
    name = unquote(m.group(1)) if m else unquote(os.path.basename(urlparse(url).path))
    stem, ext = os.path.splitext(name)
    if not ext or len(ext) > 6:
        content_type = resp.headers.get('Content-Type', '').split(';')[0].strip().lower()
        ext = {
            'video/mp4': '.mp4', 'audio/mpeg': '.mp3', 'audio/mp4': '.m4a', 'image/jpeg': '.jpg',
            'image/png': '.png', 'image/webp': '.webp', 'application/pdf': '.pdf',
        }.get(content_type, f'.{fallback_ext}' if fallback_ext else '.bin')
    return f"{safe_filename(stem, 'file')}{ext}"


def download_direct(url, workdir, limit_bytes, filename=None, fallback_ext=''):
    """Stream a plain file URL to disk; every redirect is re-checked against private addresses."""
    try:
        resp = safe_stream_get(url, {'User-Agent': UA, 'Accept': '*/*'}, timeout=30)
    except Exception as exc:
        raise DownloadError(str(exc)) from exc
    try:
        final_host = (urlparse(resp.url).hostname or '').lower()
        content_type = resp.headers.get('Content-Type', '')
        if resp.status_code not in (200, 206) or final_host == 'accounts.google.com' or content_type.startswith('text/html'):
            raise DownloadError(f"HTTP {resp.status_code} ({content_type})")
        length = resp.headers.get('Content-Length', '')
        if length.isdigit() and int(length) > limit_bytes:
            raise TooLarge(int(length))
        name = safe_filename(filename) if filename else _filename_from_response(resp, url, fallback_ext)
        path = os.path.join(workdir, name)
        total = 0
        with open(path, 'wb') as fh:
            for chunk in resp.iter_content(chunk_size=64 * 1024):
                if not chunk:
                    continue
                total += len(chunk)
                if total > limit_bytes:
                    raise TooLarge(total)
                fh.write(chunk)
        if total == 0:
            raise DownloadError('Empty response')
        return path
    finally:
        resp.close()


def download_video(url, option, workdir, max_height, limit_bytes):
    """Download one video option; returns the file path."""
    if option['direct'] and option['item'] is None:
        return download_direct(option['url'], workdir, limit_bytes, fallback_ext='mp4')

    extra = {'max_filesize': limit_bytes, 'noprogress': True}
    if option['item'] is not None:
        # One item of a carousel: let yt-dlp pick and mux the formats for that entry.
        extra['playlist_items'] = str(option['item'])
        format_id = None
    else:
        extra['noplaylist'] = True
        format_id = option['format_id']
    try:
        YtDlpService.download_media(url, format_id, False, workdir, max_height=max_height, extra_opts=extra)
        path = _largest_file(workdir)
    except Exception:
        path = None
    if not path:
        if option['size'] and option['size'] > limit_bytes:
            raise TooLarge(option['size'])
        if option['url'] and (option['direct'] or option.get('has_audio')):
            return download_direct(option['url'], workdir, limit_bytes, fallback_ext='mp4')
        raise DownloadError('yt-dlp produced no file')
    size = os.path.getsize(path)
    if size > limit_bytes:
        raise TooLarge(size)
    return path


def download_audio(url, workdir, limit_bytes, title=None, artist=None, direct_url=None, prefer_direct=False):
    """Best audio of a link as MP3 (or the original m4a/mp3 when ffmpeg is missing)."""
    src_dir = os.path.join(workdir, 'src')
    os.makedirs(src_dir, exist_ok=True)

    def via_ytdlp():
        YtDlpService.download_media(url, None, True, src_dir, extra_opts={'max_filesize': limit_bytes, 'noplaylist': True, 'noprogress': True})
        found = _largest_file(src_dir)
        if not found:
            raise DownloadError('yt-dlp produced no audio')
        return found

    def via_direct():
        if not direct_url:
            raise DownloadError('No direct audio URL')
        return download_direct(direct_url, src_dir, limit_bytes, fallback_ext='mp3')

    attempts = [via_direct, via_ytdlp] if prefer_direct else [via_ytdlp, via_direct]
    src, errors = None, []
    for attempt in attempts:
        try:
            src = attempt()
            break
        except TooLarge:
            raise
        except Exception as exc:  # try the next source
            errors.append(f"{attempt.__name__}: {exc}")
    if not src:
        raise DownloadError('; '.join(errors) or 'no audio')

    if services.FFMPEG_PATH:
        dst = os.path.join(workdir, f"{safe_filename(title or 'audio')}.mp3")
        to_mp3(src, dst, title=title, artist=artist)
    elif os.path.splitext(src)[1].lower() in ('.mp3', '.m4a'):
        dst = src
    else:
        raise DownloadError('ffmpeg is required to convert this audio')
    size = os.path.getsize(dst)
    if size > limit_bytes:
        raise TooLarge(size)
    return dst


# --- ffmpeg --------------------------------------------------------------------------

def _ffmpeg(args, timeout=300, capture_stdout=False):
    if not services.FFMPEG_PATH:
        raise DownloadError('ffmpeg not found')
    return subprocess.run(
        [services.FFMPEG_PATH, '-hide_banner', '-nostdin', *args],
        stdout=subprocess.PIPE if capture_stdout else subprocess.DEVNULL,
        stderr=subprocess.PIPE, timeout=timeout,
    )


def probe(path):
    """{'duration': float, 'width': int, 'height': int} read from ffmpeg's banner (no ffprobe needed)."""
    info = {'duration': 0.0, 'width': 0, 'height': 0}
    if not services.FFMPEG_PATH:
        return info
    try:
        err = _ffmpeg(['-i', path], timeout=30).stderr.decode('utf-8', 'replace')
    except Exception:
        return info
    m = re.search(r'Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)', err)
    if m:
        info['duration'] = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    m = re.search(r'Stream #[^\n]*Video:[^\n]*?\b(\d{2,5})x(\d{2,5})\b', err)
    if m:
        info['width'], info['height'] = int(m.group(1)), int(m.group(2))
    return info


def to_mp3(src, dst, title=None, artist=None, bitrate='192k'):
    args = ['-y', '-i', src, '-vn', '-map', '0:a:0', '-map_metadata', '-1',
            '-c:a', 'libmp3lame', '-b:a', bitrate, '-id3v2_version', '3']
    if title:
        args += ['-metadata', f'title={title[:200]}']
    if artist:
        args += ['-metadata', f'artist={artist[:200]}']
    proc = _ffmpeg([*args, dst], timeout=900)
    if proc.returncode != 0 or not os.path.exists(dst):
        raise DownloadError('ffmpeg mp3 conversion failed: ' + proc.stderr.decode('utf-8', 'replace')[-300:])
    return dst


def clip_wav(src, start, seconds=12):
    """`seconds` of audio from `start` as 16 kHz mono WAV bytes - what Shazam fingerprints.

    ffmpeg can't fill in a WAV header's sizes when writing to a pipe (the decoder then
    reports "unexpected end of file"), so it outputs raw PCM and the header is built here."""
    proc = _ffmpeg(['-ss', f'{max(start, 0):.2f}', '-t', str(seconds), '-i', src, '-vn',
                    '-ac', '1', '-ar', '16000', '-f', 's16le', 'pipe:1'], timeout=60, capture_stdout=True)
    if proc.returncode != 0 or len(proc.stdout) < 16000:  # under ~0.5 s of audio
        raise DownloadError('Could not decode audio')
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(proc.stdout)
    return buf.getvalue()


def make_thumbnail(source, workdir):
    """Telegram audio/video thumbnail: JPEG, at most 320x320 and 200 KB. `source` is a URL or a path."""
    try:
        if source.startswith(('http://', 'https://')):
            source = download_direct(source, workdir, 8 * 1024 * 1024, filename=f'thumb_src_{uuid.uuid4().hex[:6]}', fallback_ext='jpg')
        with Image.open(source) as img:
            img = img.convert('RGB')
            img.thumbnail((320, 320))
            out = os.path.join(workdir, f'thumb_{uuid.uuid4().hex[:6]}.jpg')
            for quality in (85, 70, 55):
                img.save(out, 'JPEG', quality=quality)
                if os.path.getsize(out) <= 200 * 1024:
                    return out
    except Exception:
        return None
    return None


# --- search / pdf --------------------------------------------------------------------

def search_youtube(query, limit=8):
    """Music search on YouTube: [{'id', 'title', 'uploader', 'duration', 'url'}]."""
    opts = YtDlpService._get_base_opts()
    opts.update({'skip_download': True, 'extract_flat': 'in_playlist', 'ignoreerrors': True})
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"ytsearch{limit + 4}:{query}", download=False) or {}
    results = []
    for entry in info.get('entries') or []:
        if not entry or not entry.get('id'):
            continue
        duration = entry.get('duration')
        if not duration or duration > MAX_SEARCH_DURATION:  # live streams have no duration
            continue
        results.append({
            'id': entry['id'],
            'title': entry.get('title') or 'Audio',
            'uploader': entry.get('channel') or entry.get('uploader') or '',
            'duration': int(duration),
            'url': f"https://www.youtube.com/watch?v={entry['id']}",
        })
        if len(results) >= limit:
            break
    return results


def make_pdf(image_paths, out_path, page_size='a4'):
    return ImageConverterService.convert_images_to_pdf(
        image_paths, out_path, page_size=page_size, orientation='auto', margin_mm=0, quality=90)


def format_duration(seconds):
    return YtDlpService._format_duration(seconds) if seconds else ''
