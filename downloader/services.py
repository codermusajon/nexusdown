import os
import glob
import shutil
import uuid
import re
import html
import requests
from pathlib import Path
from urllib.parse import urlparse, unquote, parse_qs
from PIL import Image
import img2pdf
import yt_dlp
from django.conf import settings


def _find_ffmpeg():
    """Locate the ffmpeg binary. shutil.which() alone misses installs done via winget/choco
    mid-session, since this process's PATH was captured at launch and a package manager only
    updates the registry - the running process never sees it without a full restart. Checking
    the common Windows install locations directly sidesteps that timing issue."""
    override = os.environ.get('FFMPEG_PATH', '').strip()
    if override and os.path.exists(override):
        return override
    found = shutil.which('ffmpeg')
    if found:
        return found
    candidates = [
        r'C:\ffmpeg\bin\ffmpeg.exe',
        r'C:\ProgramData\chocolatey\bin\ffmpeg.exe',
        *glob.glob(os.path.expandvars(
            r'%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg_*\ffmpeg-*-full_build\bin\ffmpeg.exe'
        )),
    ]
    found = next((c for c in candidates if os.path.exists(c)), None)
    if found:
        return found
    # Shared hosts have no system ffmpeg; the imageio-ffmpeg wheel ships a static binary.
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


# ffmpeg is required to merge a video-only adaptive stream (1080p+) with a
# separate audio track. Without it, an explicit video-only format_id downloads
# silent - see YtDlpService.download_media.
FFMPEG_PATH = _find_ffmpeg()
FFMPEG_AVAILABLE = FFMPEG_PATH is not None


# TLS verification for outbound requests. Some ISPs in blocked regions break TLS to
# these hosts; set SSL_VERIFY=false in the environment to opt out rather than disabling
# certificate checks for everyone.
SSL_VERIFY = getattr(settings, 'SSL_VERIFY', True)

SHORTENER_HOSTS = {'vm.tiktok.com', 'vt.tiktok.com', 'youtu.be', 't.co', 'bit.ly', 'tinyurl.com'}


class InstagramFallbackError(Exception):
    """Raised when Instagram fallback parsing fails to find media."""


class YtDlpService:
    # 'web' unlocks the full adaptive ladder (1080p+ video-only + separate audio),
    # but YouTube gates those formats behind a GVS PO Token. yt-dlp mints one
    # automatically from COOKIES_FILE via a local bgutil-ytdlp-pot-provider server
    # (see https://github.com/Brainicism/bgutil-ytdlp-pot-provider) if one is
    # reachable at its default http://127.0.0.1:4416 - run it yourself for local
    # dev; without it (or without cookies) this just degrades to legacy 360p,
    # same as before. ios/android/mweb stay as anonymous fallbacks.
    #
    # innertube_host: yt-dlp's own innertube API calls normally go to
    # www.youtube.com, which returns the full adaptive ladder (1080p+). Only override
    # it on hosts whose outbound access is limited to an allowlist that excludes
    # youtube.com (e.g. PythonAnywhere's free tier, where googleapis.com is allowed but
    # youtube.com is not): there, set YT_INNERTUBE_HOST=youtubei.googleapis.com, YouTube's
    # own alternate hostname for the same API, to route around that restriction. Do NOT
    # force it on an unrestricted host: YouTube then withholds the adaptive formats and
    # returns only up to 360p.
    #
    # player_client: yt-dlp's own default client set is kept unless YT_PLAYER_CLIENTS
    # (comma-separated, e.g. "web,ios,android,mweb") is set. Forcing that list broke
    # extraction with yt-dlp 2026.x: YouTube's SABR rollout left only storyboard formats,
    # so every YouTube download failed with "Requested format is not available".
    YOUTUBE_EXTRACTOR_ARGS = {
        'youtube': {
            **({'innertube_host': [os.environ['YT_INNERTUBE_HOST'].strip()]}
               if os.environ.get('YT_INNERTUBE_HOST', '').strip() else {}),
            **({'player_client': [c.strip() for c in os.environ['YT_PLAYER_CLIENTS'].split(',') if c.strip()]}
               if os.environ.get('YT_PLAYER_CLIENTS', '').strip() else {}),
        }
    }

    # Cookies file path — export from Chrome/Edge while logged into Instagram
    COOKIES_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'cookies.txt')

    @staticmethod
    def _parse_instagram_fallback(url, page_html):
        """Extract usable media URLs from Instagram HTML when yt-dlp returns empty metadata."""
        cleaned_html = page_html or ''
        video_formats = []
        thumbnail = ''

        patterns = [
            r'"video_url":"([^"]+)"',
            r'"display_url":"([^"]+)"',
            r'"thumbnail_src":"([^"]+)"',
        ]
        for pattern in patterns:
            match = re.search(pattern, cleaned_html)
            if match:
                media_url = match.group(1).replace('\\u0026', '&').replace('&amp;', '&')
                if 'mp4' in media_url.lower() or 'video' in media_url.lower():
                    video_formats.append({
                        'format_id': 'ig_fallback_video',
                        'resolution': 'HD Video',
                        'height': 1080,
                        'ext': 'mp4',
                        'filesize_mb': 0,
                        'label': 'Instagram Video (Fallback)',
                        'download_url': media_url,
                    })
                else:
                    thumbnail = media_url
                    video_formats.append({
                        'format_id': 'ig_fallback_photo',
                        'resolution': 'HQ Photo',
                        'height': 1080,
                        'ext': 'jpg',
                        'filesize_mb': 0,
                        'label': 'Instagram Photo (Fallback)',
                        'download_url': media_url,
                    })
                break

        if not video_formats and 'instagram.com' in url:
            og_image = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', cleaned_html)
            if og_image:
                photo_url = og_image.group(1).replace('&amp;', '&')
                video_formats.append({
                    'format_id': 'ig_fallback_photo',
                    'resolution': 'HQ Photo',
                    'height': 1080,
                    'ext': 'jpg',
                    'filesize_mb': 0,
                    'label': 'Instagram Photo (Fallback)',
                    'download_url': photo_url,
                })
                thumbnail = photo_url

        return {
            'title': 'Instagram Media',
            'thumbnail': thumbnail,
            'video_formats': video_formats,
        }

    @staticmethod
    def _get_base_opts():
        """Base yt-dlp options shared across all operations."""
        opts = {
            'quiet': True,
            'no_warnings': True,
            'nocheckcertificate': not SSL_VERIFY,
            'geo_bypass': True,
            'extractor_args': YtDlpService.YOUTUBE_EXTRACTOR_ARGS,
            'http_headers': {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            },
            # Needed to solve YouTube's 'n' signature challenge for the 'web' client.
            # Degrades to a warning (not an error) if Node isn't installed.
            'js_runtimes': {'node': {}},
            'remote_components': ['ejs:npm'],
        }
        if os.path.exists(YtDlpService.COOKIES_FILE):
            opts['cookiefile'] = YtDlpService.COOKIES_FILE
        if FFMPEG_PATH:
            opts['ffmpeg_location'] = FFMPEG_PATH
        return opts

    @staticmethod
    def _unshorten_url(url):
        """Expand short URLs like vm.tiktok.com, vt.tiktok.com, youtu.be, t.co."""
        # Match on the exact hostname: a substring check ('t.co' in url) also matches
        # test.com, cut.co.uk, etc.
        try:
            host = (urlparse(url).hostname or '').lower()
        except ValueError:
            return url
        if host in SHORTENER_HOSTS:
            try:
                resp = requests.head(
                    url,
                    allow_redirects=True,
                    headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'},
                    timeout=10,
                    verify=SSL_VERIFY
                )
                if resp.url:
                    return resp.url
            except Exception:
                pass
        return url

    @staticmethod
    def _get_best_thumbnail(thumbnails):
        """Find the highest resolution thumbnail/photo URL even when width/height are None."""
        if not thumbnails:
            return {}

        def score_thumb(t):
            if not isinstance(t, dict):
                return -1
            w = t.get('width') or 0
            h = t.get('height') or 0
            url = t.get('url') or ''
            if w and h:
                return w * h
            if not url:
                return 0
            # Meta/Instagram CDN original uncropped full-resolution photo tag
            if 'dst-jpg' in url and not re.search(r'[sp]\d+x\d+', url):
                return 100_000_000
            dim_match = re.search(r'[sp](\d+)x(\d+)', url)
            if dim_match:
                return int(dim_match.group(1)) * int(dim_match.group(2))
            any_dim = re.search(r'(\d{3,4})x(\d{3,4})', url)
            if any_dim:
                return int(any_dim.group(1)) * int(any_dim.group(2))
            return 1

        best = max(thumbnails, key=score_thumb)
        w = best.get('width')
        h = best.get('height')
        url = best.get('url', '')
        if (not w or not h) and url:
            dim_match = re.search(r'(\d{3,4})x(\d{3,4})', url)
            if dim_match:
                w = int(dim_match.group(1))
                h = int(dim_match.group(2))
            elif 'dst-jpg' in url:
                w = 1080
                h = 1920

        return {
            'url': url,
            'width': w or 1080,
            'height': h or 1920,
            'raw': best
        }

    @staticmethod
    def _fetch_tiktok_fallback(url):
        """Fallback extractor for TikTok using unblocked API service to bypass regional ISP blocks."""
        try:
            # Unshorten vm.tiktok.com / vt.tiktok.com links via external unblocked API if local connection is blocked
            if 'vm.tiktok.com' in url or 'vt.tiktok.com' in url:
                try:
                    unshort_resp = requests.get(f"https://unshorten.me/json/{url}", timeout=8)
                    if unshort_resp.ok:
                        unshort_data = unshort_resp.json()
                        if unshort_data.get('success') and unshort_data.get('resolved_url'):
                            url = unshort_data['resolved_url']
                except Exception:
                    pass

            resp = requests.post(
                'https://www.tikwm.com/api/',
                data={'url': url, 'hd': 1},
                headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'},
                timeout=12,
                verify=SSL_VERIFY
            )
            if resp.ok:
                res = resp.json()
                if res.get('code') == 0 and res.get('data'):
                    d = res['data']
                    title = d.get('title', 'TikTok Media')
                    author_data = d.get('author') or {}
                    uploader = author_data.get('nickname') or author_data.get('unique_id') or 'TikTok User'
                    cover = d.get('cover', '') or d.get('origin_cover', '')
                    video_url = d.get('hdplay') or d.get('play', '')
                    audio_url = d.get('music', '')
                    images = d.get('images', [])

                    video_formats = []
                    if images:
                        for idx, img_url in enumerate(images, 1):
                            video_formats.append({
                                'format_id': f'photo_{idx}',
                                'resolution': f'Photo #{idx}',
                                'height': 1080,
                                'ext': 'jpg',
                                'filesize_mb': 0,
                                'label': f'Photo #{idx} (HQ)',
                                'download_url': img_url
                            })
                    elif video_url:
                        video_formats.append({
                            'format_id': 'tiktok_hd',
                            'resolution': 'HD Video',
                            'height': 1080,
                            'ext': 'mp4',
                            'filesize_mb': round((d.get('hd_size') or d.get('size') or 0) / (1024 * 1024), 1),
                            'label': 'HD Video (Suvsiz / No Watermark)',
                            'download_url': video_url
                        })

                    return {
                        'status': 'success',
                        'title': title,
                        'uploader': uploader,
                        'thumbnail': cover,
                        'video_formats': video_formats,
                        'audio_url': audio_url,
                        'duration': d.get('duration', 0),
                        'duration_str': YtDlpService._format_duration(d.get('duration', 0)),
                        'fallback_url': video_url,
                        'original_url': url
                    }
        except Exception:
            pass
        return None

    @staticmethod
    def inspect_url(url):
        """Extract metadata and direct media stream links for videos, audio, and photo carousels."""
        google_link = GoogleDriveService.parse(url)
        if google_link:
            return GoogleDriveService.inspect(google_link)

        url = YtDlpService._unshorten_url(url)
        
        # Immediate fallback check for TikTok URLs to bypass regional ISP restrictions
        if 'tiktok.com' in url:
            tiktok_res = YtDlpService._fetch_tiktok_fallback(url)
            if tiktok_res and tiktok_res.get('video_formats'):
                return tiktok_res

        ydl_opts = YtDlpService._get_base_opts()
        ydl_opts['skip_download'] = True
        ydl_opts['ignoreerrors'] = True

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                # 1st pass: Raw extraction with process=False for carousels & photo posts
                info = ydl.extract_info(url, download=False, process=False)

                title = info.get('title', 'Unknown Title') if info else 'Unknown Title'
                thumbnail = info.get('thumbnail', '') if info else ''
                duration = info.get('duration', 0) if info else 0
                uploader = info.get('uploader', info.get('channel', info.get('extractor_key', 'Unknown Uploader'))) if info else 'Unknown Uploader'
                fallback_url = info.get('url', '') if info else ''
                video_formats_local = []
                audio_url = ""

                entries = info.get('entries') or [] if info else []
                if entries:
                    for idx, entry in enumerate(entries, 1):
                        if not entry or not isinstance(entry, dict):
                            continue
                        entry_title = entry.get('title') or f"Media #{idx}"
                        
                        # Extract video formats in carousel entry
                        entry_formats = entry.get('formats') or []
                        for f in entry_formats:
                            height = f.get('height')
                            f_url = f.get('url')
                            if height and height >= 144 and f_url:
                                video_formats_local.append({
                                    'format_id': f.get('format_id', f"entry_vid_{idx}"),
                                    'resolution': f"{height}p",
                                    'height': height,
                                    'ext': f.get('ext', 'mp4'),
                                    'filesize_mb': round((f.get('filesize') or 0) / (1024 * 1024), 1),
                                    'label': f"Video #{idx} ({height}p)",
                                    'download_url': f_url
                                })

                        # Extract highest-res photo in carousel entry
                        entry_thumbs = entry.get('thumbnails') or []
                        if entry_thumbs:
                            best_thumb = YtDlpService._get_best_thumbnail(entry_thumbs)
                            thumb_url = best_thumb.get('url')
                            if thumb_url:
                                w = best_thumb.get('width', 0)
                                h = best_thumb.get('height', 0)
                                dim_str = f"{w}x{h}" if w and h else "HQ"
                                video_formats_local.append({
                                    'format_id': f"photo_{idx}",
                                    'resolution': f"Photo #{idx}",
                                    'height': h or 1080,
                                    'ext': 'jpg',
                                    'filesize_mb': 0,
                                    'label': f"Photo #{idx} ({dim_str})",
                                    'download_url': thumb_url
                                })

                # 2nd pass: Full process inspection for single videos/audio if no carousel entries found
                if not video_formats_local:
                    full_info = ydl.extract_info(url, download=False)
                    if not full_info:
                        # YouTube's PO-token minting is flaky under repeat/concurrent hits on
                        # the same video id - one quiet retry recovers most of these.
                        full_info = ydl.extract_info(url, download=False)
                    if full_info:
                        title = full_info.get('title', title)
                        thumbnail = full_info.get('thumbnail', thumbnail)
                        duration = full_info.get('duration', duration)
                        fallback_url = full_info.get('url', fallback_url)
                        youtube_id = full_info.get('id') if ('youtube.com' in url or 'youtu.be' in url) else None
                        embed_url = f"https://www.youtube.com/embed/{youtube_id}?autoplay=1&enablejsapi=1" if youtube_id else None
                        raw_formats = full_info.get('formats', [])

                        # Extract all audio formats and choose highest bitrate stream
                        audio_formats = [
                            f for f in raw_formats
                            if (f.get('vcodec') == 'none' or not f.get('vcodec')) and f.get('acodec') not in ['none', None] and f.get('url')
                        ]
                        if audio_formats:
                            best_audio_fmt = max(
                                audio_formats,
                                key=lambda a: (a.get('abr') or 0, a.get('tbr') or 0, a.get('filesize') or 0)
                            )
                            audio_url = best_audio_fmt.get('url')

                        # Filter and deduplicate formats to prioritize highest qualities (8K, 4K, 2K, 1080p, 720p, etc.)
                        best_by_height = {}
                        for f in raw_formats:
                            height = f.get('height')
                            ext = f.get('ext', 'mp4')
                            f_url = f.get('url', '') or fallback_url
                            if not height or height < 144 or not f_url:
                                continue
                            if ext not in ['mp4', 'webm', 'mkv']:
                                continue

                            filesize = f.get('filesize') or f.get('filesize_approx') or 0
                            tbr = f.get('tbr') or 0
                            has_audio_track = bool(f.get('acodec') and f.get('acodec') != 'none')
                            # Prefer a muxed (audio-included) format at this height over a
                            # video-only adaptive stream, so picking it by format_id alone
                            # doesn't silently download a video with no sound. Then prefer
                            # MP4 container over WEBM, then higher bitrate/filesize.
                            score = (
                                (1 if has_audio_track else 0) * 10**12
                                + (1 if ext == 'mp4' else 0) * 1000000
                                + (filesize or (tbr * 1000) or 0)
                            )

                            if height not in best_by_height or score > best_by_height[height]['score']:
                                best_by_height[height] = {
                                    'format': f,
                                    'score': score
                                }

                        for height in sorted(best_by_height.keys(), reverse=True):
                            f = best_by_height[height]['format']
                            format_id = f.get('format_id')
                            ext = f.get('ext', 'mp4')
                            vcodec = f.get('vcodec', 'none')
                            acodec = f.get('acodec', 'none')
                            filesize = f.get('filesize') or f.get('filesize_approx') or 0
                            download_url = f.get('url', '') or fallback_url
                            has_audio = bool(acodec and acodec != 'none')
                            res_label = f"{height}p"

                            # Above 360p, YouTube only offers video-only adaptive streams.
                            # Merging in a separate audio track needs ffmpeg on the server;
                            # without it, skip so we never offer a silent "download".
                            if not has_audio and not FFMPEG_AVAILABLE:
                                continue

                            if height >= 4320:
                                qual_tag = f"8K Ultra HD ({ext.upper()})"
                            elif height >= 2160:
                                qual_tag = f"4K Ultra HD ({ext.upper()})"
                            elif height >= 1440:
                                qual_tag = f"2K QHD ({ext.upper()})"
                            elif height >= 1080:
                                qual_tag = f"1080p Full HD ({ext.upper()})"
                            elif height >= 720:
                                qual_tag = f"720p HD ({ext.upper()})"
                            elif height >= 480:
                                qual_tag = f"480p ({ext.upper()})"
                            elif height >= 360:
                                qual_tag = f"360p ({ext.upper()})"
                            else:
                                qual_tag = f"{height}p ({ext.upper()})"

                            video_formats_local.append({
                                'format_id': format_id,
                                'resolution': res_label,
                                'height': height,
                                'ext': ext if ext in ['mp4', 'webm'] else 'mp4',
                                'filesize': filesize,
                                'filesize_mb': round(filesize / (1024 * 1024), 1) if filesize else 0,
                                'label': qual_tag,
                                'has_audio': has_audio,
                                'vcodec': vcodec,
                                'acodec': acodec,
                                'download_url': download_url
                            })

                        # Limit to top 5 highest video formats so total options with Audio Stream is max 6
                        if video_formats_local:
                            video_formats_local = video_formats_local[:5]

                        # Single photo thumbnail fallback
                        if not video_formats_local and full_info.get('thumbnails'):
                            best_thumb = YtDlpService._get_best_thumbnail(full_info['thumbnails'])
                            if best_thumb.get('url'):
                                video_formats_local.append({
                                    'format_id': 'photo_hq',
                                    'resolution': 'Photo',
                                    'height': best_thumb.get('height', 1080),
                                    'ext': 'jpg',
                                    'filesize_mb': 0,
                                    'label': 'High-Res Photo',
                                    'download_url': best_thumb['url']
                                })

                # Instagram Fallback parser if still no formats found
                if 'instagram.com' in url and not video_formats_local:
                    ig_res = YtDlpService._fetch_instagram_fallback(url)
                    if ig_res and ig_res.get('video_formats'):
                        return ig_res

                # TikTok Fallback parser if yt-dlp pass produced no video_formats
                if 'tiktok.com' in url and not video_formats_local:
                    tiktok_res = YtDlpService._fetch_tiktok_fallback(url)
                    if tiktok_res and tiktok_res.get('video_formats'):
                        return tiktok_res

                if not video_formats_local and (thumbnail or fallback_url):
                    photo_link = thumbnail or fallback_url
                    if photo_link:
                        video_formats_local.append({
                            'format_id': 'photo_default',
                            'resolution': 'Photo',
                            'height': 1080,
                            'ext': 'jpg',
                            'filesize_mb': 0,
                            'label': 'Photo / Media',
                            'download_url': photo_link
                        })

                if not video_formats_local and not audio_url and not fallback_url:
                    if 'instagram.com' in url:
                        ig_res = YtDlpService._fetch_instagram_fallback(url)
                        if ig_res and ig_res.get('video_formats'):
                            return ig_res

                    if any(domain in url.lower() for domain in ['tiktok.com', 'vm.tiktok.com', 'vt.tiktok.com', 'instagram.com', 'twitter.com', 'x.com']):
                        return {
                            'status': 'error',
                            'error': 'Instagram/TikTok saytidan media o\'qib bo\'lmadi. Qayta urinib ko\'ring.'
                        }
                    return {
                        'status': 'error',
                        'error': 'Bu havola uchun media topilmadi yoki uni o\'qib bo\'lmadi. Havolani tekshirib, qayta urinib ko\'ring.'
                    }

                video_formats_local.sort(key=lambda x: x.get('height', 0), reverse=True)

                if not thumbnail and video_formats_local:
                    thumbnail = video_formats_local[0]['download_url']

                if not audio_url:
                    audio_url = fallback_url

                return {
                    'status': 'success',
                    'title': title,
                    'thumbnail': thumbnail,
                    'duration': duration,
                    'duration_str': YtDlpService._format_duration(duration),
                    'uploader': uploader,
                    'video_formats': video_formats_local,
                    'audio_url': audio_url,
                    'fallback_url': fallback_url,
                    'original_url': url,
                    'youtube_id': youtube_id if 'youtube_id' in locals() else None,
                    'embed_url': embed_url if 'embed_url' in locals() else None
                }
        except Exception as e:
            if 'instagram.com' in url:
                ig_res = YtDlpService._fetch_instagram_fallback(url)
                if ig_res and ig_res.get('video_formats'):
                    return ig_res

            err_msg = str(e).lower()
            if any(k in err_msg for k in ['timeout', 'connectionreseterror', 'ssl', 'connection', '10054', 'blocked', 'banned']):
                return {
                    'status': 'error',
                    'error': 'Serverda tarmoq ulanishi xatoligi yuz berdi. Qayta urinib ko\'ring.'
                }
            return {
                'status': 'error',
                'error': str(e)
            }

    @staticmethod
    def _fetch_instagram_fallback(url):
        """Fallback extractor for Instagram using Mobile User-Agents to extract media metadata."""
        mobile_user_agents = [
            'Instagram 219.0.0.12.117 Android (31/12; 480dpi; 1080x2400; samsung; SM-G998B; o1s; exynos2100; en_US; 340454471)',
            'Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1',
            'Mozilla/5.0 (Linux; Android 12; SM-S906B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/100.0.4896.127 Mobile Safari/537.36',
        ]

        video_formats = []
        thumbnail = ""
        title = "Instagram Media"

        for ua in mobile_user_agents:
            try:
                resp = requests.get(
                    url,
                    headers={
                        'User-Agent': ua,
                        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                        'Accept-Language': 'en-US,en;q=0.9',
                    },
                    timeout=12,
                    verify=SSL_VERIFY
                )
                if resp.ok:
                    page_html = resp.text

                    # Check og:video
                    og_video_match = re.search(r'<meta[^>]+property=["\']og:video["\'][^>]+content=["\']([^"\']+)', page_html) or re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:video["\']', page_html)
                    if og_video_match:
                        video_url = og_video_match.group(1).replace('&amp;', '&')
                        video_formats.append({
                            'format_id': 'ig_mobile_video',
                            'resolution': 'HD Video',
                            'height': 1080,
                            'ext': 'mp4',
                            'filesize_mb': 0,
                            'label': 'Instagram HD Video',
                            'download_url': video_url
                        })

                    # Check og:image
                    og_image_match = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', page_html) or re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']', page_html)
                    if og_image_match:
                        photo_url = og_image_match.group(1).replace('&amp;', '&')
                        thumbnail = photo_url
                        if not video_formats:
                            video_formats.append({
                                'format_id': 'ig_mobile_photo',
                                'resolution': 'HQ Photo',
                                'height': 1080,
                                'ext': 'jpg',
                                'filesize_mb': 0,
                                'label': 'Instagram HQ Photo',
                                'download_url': photo_url
                            })

                    # Check og:title
                    og_title_match = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)', page_html) or re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:title["\']', page_html)
                    if og_title_match:
                        title = html.unescape(og_title_match.group(1).replace('&amp;', '&'))



                    if video_formats:
                        break
            except Exception:
                pass

        if video_formats:
            return {
                'status': 'success',
                'title': html.unescape(title),
                'thumbnail': thumbnail or (video_formats[0]['download_url'] if video_formats else ''),
                'uploader': 'Instagram User',
                'video_formats': video_formats,
                'audio_url': video_formats[0]['download_url'] if video_formats else '',
                'duration': 0,
                'duration_str': '00:00',
                'fallback_url': video_formats[0]['download_url'] if video_formats else '',
                'original_url': url
            }

        return None



    @staticmethod
    def download_media(url, format_id, is_audio, output_dir, max_height=None, extra_opts=None):
        """Download video or audio using yt_dlp to local output directory.

        `max_height` caps the video resolution server-side (used to enforce the premium
        tier), regardless of which format_id the client asked for. `extra_opts` is merged
        into the yt-dlp options (the Telegram bot passes max_filesize).
        """
        if format_id and str(format_id).startswith('ig_fallback'):
            # Directly stream download fallback URLs
            res = FileDownloadService.download_direct_file(url, output_dir)
            return {
                'title': res['file_name'],
                'file_name': res['file_name'],
                'file_path': res['file_path'],
                'file_size': res['file_size'],
                'duration': 0
            }

        filename_tmpl = f"%(title).50s_{uuid.uuid4().hex[:8]}.%(ext)s"
        output_template = os.path.join(output_dir, filename_tmpl)

        ydl_opts = YtDlpService._get_base_opts()
        ydl_opts['outtmpl'] = output_template

        if is_audio:
            ydl_opts.update({
                'format': 'bestaudio/best',
                'postprocessors': [],
            })
        else:
            cap = f'[height<={int(max_height)}]' if max_height else ''
            # bestvideo+bestaudio requires ffmpeg to merge; without it, drop straight to
            # a single already-muxed 'best' pick so we don't hard-error mid-download.
            default_fmt = (
                f'bestvideo{cap}[ext=mp4]+bestaudio[ext=m4a]/best{cap}[ext=mp4]/best{cap}'
                if FFMPEG_AVAILABLE else f'best{cap}[ext=mp4]/best{cap}'
            )
            requested_ok = (
                format_id and re.fullmatch(r'[A-Za-z0-9_\-+]+', str(format_id))
                and format_id not in ['photo_default', 'ig_fallback_photo', 'ig_fallback_video']
            )
            if not requested_ok:
                ydl_opts['format'] = default_fmt
            elif FFMPEG_AVAILABLE:
                # format_id may be a video-only adaptive stream (1080p+); merge in
                # audio only when it actually needs it ([acodec=none]).
                ydl_opts['format'] = (
                    f'{format_id}{cap}[acodec=none]+bestaudio[ext=m4a]/{format_id}{cap}/{default_fmt}'
                )
            else:
                # No ffmpeg: use the requested id as-is (already muxed - inspect_url
                # never offers a video-only id when ffmpeg is unavailable).
                ydl_opts['format'] = f'{format_id}{cap}/{default_fmt}'

        if extra_opts:
            ydl_opts.update(extra_opts)

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                downloaded_file = ydl.prepare_filename(info)
                
                # Check if file exists or check actual created file
                if not os.path.exists(downloaded_file):
                    # Search directory for file with matching UUID prefix
                    base_name = os.path.basename(downloaded_file).split('_')[-1].split('.')[0]
                    for file in os.listdir(output_dir):
                        if base_name in file:
                            downloaded_file = os.path.join(output_dir, file)
                            break

                file_size = os.path.getsize(downloaded_file) if os.path.exists(downloaded_file) else 0
                file_name = os.path.basename(downloaded_file)

                return {
                    'title': info.get('title', file_name),
                    'file_name': file_name,
                    'file_path': downloaded_file,
                    'file_size': file_size,
                    'duration': info.get('duration', 0)
                }
        except Exception:
            # Let the caller decide what to do. Falling back to a raw HTTP download of a
            # page URL (e.g. youtube.com/watch?v=...) just saved the HTML as a .bin file.
            raise

    @staticmethod
    def _format_duration(seconds):
        if not seconds:
            return "00:00"
        m, s = divmod(int(seconds), 60)
        h, m = divmod(m, 60)
        if h > 0:
            return f"{h:02d}:{m:02d}:{s:02d}"
        return f"{m:02d}:{s:02d}"


def cleanup_old_downloads(directory, max_age_seconds):
    """Delete regular files in `directory` not modified for `max_age_seconds`; returns how many."""
    import time
    cutoff = time.time() - max_age_seconds
    removed = 0
    try:
        entries = list(os.scandir(directory))
    except OSError:
        return 0
    for entry in entries:
        try:
            if entry.is_file(follow_symlinks=False) and entry.stat().st_mtime < cutoff:
                os.remove(entry.path)
                removed += 1
        except OSError:
            continue
    return removed


class GoogleDriveService:
    """Turns public Google Drive / Docs links into direct download links.

    The links point straight at Google, so the visitor's browser downloads the file and
    this server never proxies it. Only the file/document id is taken from the user's URL
    (and validated), never a host, so nothing user-controlled is fetched.
    """

    ID_RE = re.compile(r'^[A-Za-z0-9_-]{10,200}$')
    DOC_PATH_RE = re.compile(r'^/(document|spreadsheets|presentation)/(?:u/\d+/)?d/([^/]+)')
    FILE_PATH_RE = re.compile(r'^/file/(?:u/\d+/)?d/([^/]+)')
    # (export format, label, extension) per Google Docs editor.
    DOC_EXPORTS = {
        'document': [('pdf', 'PDF', 'pdf'), ('docx', 'Word (DOCX)', 'docx'), ('txt', 'Oddiy matn (TXT)', 'txt')],
        'spreadsheets': [('xlsx', 'Excel (XLSX)', 'xlsx'), ('pdf', 'PDF', 'pdf'), ('csv', 'CSV (birinchi varaq)', 'csv')],
        'presentation': [('pptx', 'PowerPoint (PPTX)', 'pptx'), ('pdf', 'PDF', 'pdf')],
    }
    DOC_KIND_NAMES = {'document': 'Google Hujjat', 'spreadsheets': 'Google Jadval', 'presentation': 'Google Taqdimot'}
    PRIVATE_MSG = ("Fayl ochiq emas yoki topilmadi. Google Drive'da 'Ulashish' → 'Havolasi bor har kim' "
                   "(Ko'rish huquqi) qilib qo'yib, qayta urinib ko'ring.")

    @staticmethod
    def parse(url):
        """Return {'kind': 'file'|'doc'|'folder'|'unsupported', ...} for a Google link, or None for any other host."""
        try:
            parsed = urlparse(url)
            host = (parsed.hostname or '').lower()
        except ValueError:
            return None
        if host not in ('drive.google.com', 'docs.google.com'):
            return None

        path, query = parsed.path, parse_qs(parsed.query)
        m = GoogleDriveService.DOC_PATH_RE.match(path)
        if m and host == 'docs.google.com':
            if GoogleDriveService.ID_RE.match(m.group(2)):
                return {'kind': 'doc', 'doc_type': m.group(1), 'id': m.group(2)}
            return {'kind': 'unsupported'}  # e.g. /d/e/2PACX... "published to web" links

        m = GoogleDriveService.FILE_PATH_RE.match(path)
        file_id = m.group(1) if m else (query.get('id') or [''])[0] if path in ('/open', '/uc') else ''
        if file_id:
            return {'kind': 'file', 'id': file_id} if GoogleDriveService.ID_RE.match(file_id) else {'kind': 'unsupported'}
        if '/folders/' in path:
            return {'kind': 'folder'}
        return {'kind': 'unsupported'}

    @staticmethod
    def file_url(file_id):
        return f"https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t"

    @staticmethod
    def export_url(doc_type, doc_id, fmt):
        return f"https://docs.google.com/{doc_type}/d/{doc_id}/export?format={fmt}"

    @staticmethod
    def _probe(url):
        """Ask Google for the headers only. Returns ('public'|'private'|'unknown', filename, size_bytes)."""
        try:
            resp = requests.get(
                url,
                headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'},
                stream=True, timeout=8, verify=SSL_VERIFY,
            )
        except requests.RequestException:
            return 'unknown', None, None  # e.g. host can't reach Google; the links may still work for the visitor
        try:
            final_host = (urlparse(resp.url).hostname or '').lower()
            if final_host == 'accounts.google.com' or resp.status_code in (401, 403, 404):
                return 'private', None, None
            if resp.status_code != 200:
                return 'unknown', None, None
            filename = None
            disposition = resp.headers.get('Content-Disposition', '')
            m = re.search(r"filename\*=(?:UTF-8|utf-8)''([^;]+)", disposition)
            if m:
                filename = unquote(m.group(1))
            else:
                m = re.search(r'filename=["\']?([^"\';]+)', disposition)
                if m:
                    filename = m.group(1)
            size = resp.headers.get('Content-Length')
            return 'public', filename, int(size) if size and size.isdigit() else None
        finally:
            resp.close()

    @staticmethod
    def inspect(parsed):
        kind = parsed['kind']
        if kind == 'folder':
            return {'status': 'error', 'error': "Google Drive papkalarini yuklab bo'lmaydi. Papka ichidagi alohida faylning havolasini kiriting."}
        if kind == 'unsupported':
            return {'status': 'error', 'error': "Bu Google havolasi qo'llab-quvvatlanmaydi. Fayl yoki hujjatning oddiy 'Ulashish' havolasini kiriting."}

        if kind == 'file':
            link = GoogleDriveService.file_url(parsed['id'])
            state, filename, size = GoogleDriveService._probe(link)
            if state == 'private':
                return {'status': 'error', 'error': GoogleDriveService.PRIVATE_MSG}
            title = filename or 'Google Drive fayli'
            ext = os.path.splitext(title)[1].lstrip('.').lower() or 'fayl'
            files = [{
                'format_id': 'gdrive_file',
                'label': f"Asl faylni yuklab olish ({ext.upper()})" if ext != 'fayl' else 'Asl faylni yuklab olish',
                'ext': ext,
                'download_url': link,
                'filename': title,
                'filesize_mb': round(size / (1024 * 1024), 1) if size else None,
            }]
            uploader = 'Google Drive'
        else:
            doc_type, doc_id = parsed['doc_type'], parsed['id']
            exports = GoogleDriveService.DOC_EXPORTS[doc_type]
            state, filename, _ = GoogleDriveService._probe(GoogleDriveService.export_url(doc_type, doc_id, exports[0][0]))
            if state == 'private':
                return {'status': 'error', 'error': GoogleDriveService.PRIVATE_MSG}
            title = os.path.splitext(filename)[0] if filename else GoogleDriveService.DOC_KIND_NAMES[doc_type]
            # An uploaded Word/Excel file keeps its old extension in the name; don't produce "x.docx.pdf".
            base_name = re.sub(r'\.(docx?|xlsx?|pptx?|odt|ods|odp|pdf|txt|csv)$', '', title, flags=re.IGNORECASE)
            files = [{
                'format_id': f'gdoc_{fmt}',
                'label': label,
                'ext': ext,
                'download_url': GoogleDriveService.export_url(doc_type, doc_id, fmt),
                'filename': f'{base_name}.{ext}',
                'filesize_mb': None,
            } for fmt, label, ext in exports]
            uploader = GoogleDriveService.DOC_KIND_NAMES[doc_type]

        return {
            'status': 'success',
            'title': title,
            'thumbnail': '',
            'duration': 0,
            'duration_str': '',
            'uploader': uploader,
            'video_formats': [],
            'audio_url': '',
            'fallback_url': '',
            'files': files,
            'original_url': '',
            'youtube_id': None,
            'embed_url': None,
        }


class FileDownloadService:
    @staticmethod
    def is_safe_url(url):
        """Validate URL to prevent SSRF against internal/loopback/cloud metadata services."""
        if not url or not isinstance(url, str):
            return False
        try:
            import ipaddress
            import socket
            parsed = urlparse(url.strip())
            if parsed.scheme not in ('http', 'https'):
                return False
            hostname = parsed.hostname
            if not hostname or hostname.lower() in ('localhost', '127.0.0.1', '::1', '0.0.0.0', '169.254.169.254'):
                return False
            ip_str = socket.gethostbyname(hostname)
            ip = ipaddress.ip_address(ip_str)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
                return False
            return True
        except Exception:
            return False

    @staticmethod
    def download_direct_file(url, output_dir):
        """Download file directly from HTTP/HTTPS URL with streaming."""
        if not FileDownloadService.is_safe_url(url):
            raise ValueError("Direct download refused: Invalid or private target URL.")

        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        
        response = requests.get(url, headers=headers, stream=True, timeout=30)
        response.raise_for_status()

        # Determine file name
        content_disposition = response.headers.get('Content-Disposition')
        file_name = None
        
        if content_disposition:
            names = re.findall('filename=["\']?([^"\';]+)["\']?', content_disposition)
            if names:
                file_name = names[0]

        if not file_name:
            parsed_path = urlparse(url).path
            file_name = unquote(os.path.basename(parsed_path))

        if not file_name or '.' not in file_name:
            file_name = f"download_{uuid.uuid4().hex[:8]}.bin"
            
        file_name = f"{uuid.uuid4().hex[:6]}_{file_name}"
        file_path = os.path.join(output_dir, file_name)

        total_size = 0
        with open(file_path, 'wb') as f:
            for chunk in response.iter_content(chunk_size=65536):
                if chunk:
                    f.write(chunk)
                    total_size += len(chunk)

        return {
            'file_name': file_name,
            'file_path': file_path,
            'file_size': total_size,
            'original_url': url
        }


import zipfile
from PIL import ImageDraw, ImageFont

class ImageConverterService:
    PAGE_SIZES_300DPI = {
        'a4': (2480, 3508),
        'letter': (2550, 3300),
        'legal': (2550, 4200),
        'a3': (3508, 4960),
        'a5': (1748, 2480),
    }

    @staticmethod
    def convert_images_to_pdf(image_paths, output_path, rotations=None, page_size='a4', orientation='auto', margin_mm=0, quality=90, page_numbers=False):
        """
        Convert a list of images to a customized single PDF document.
        Supports rotations per image, page sizes (A4, Letter, Legal, etc.), orientation, margins, quality, and page numbers.
        """
        valid_paths = [p for p in image_paths if os.path.exists(p)]
        if not valid_paths:
            raise ValueError("No valid image files provided.")

        rotations = rotations or [0] * len(valid_paths)
        if len(rotations) < len(valid_paths):
            rotations += [0] * (len(valid_paths) - len(rotations))

        margin_px = int(float(margin_mm) * 11.81)  # ~11.81 px per mm at 300 DPI
        processed_pages = []
        total_pages = len(valid_paths)

        for idx, path in enumerate(valid_paths):
            rot_deg = int(rotations[idx] or 0) % 360
            with Image.open(path) as img:
                img = img.convert('RGB')
                
                # Apply rotation (Pillow rotate is CCW, so -rot_deg for CW)
                if rot_deg != 0:
                    img = img.rotate(-rot_deg, expand=True)

                img_w, img_h = img.size

                # Determine canvas size based on page_size & orientation
                ps_key = str(page_size).lower().strip()
                if ps_key == 'fit' or ps_key not in ImageConverterService.PAGE_SIZES_300DPI:
                    canvas_w = img_w + (2 * margin_px)
                    canvas_h = img_h + (2 * margin_px)
                else:
                    base_w, base_h = ImageConverterService.PAGE_SIZES_300DPI[ps_key]
                    ori_key = str(orientation).lower().strip()
                    if ori_key == 'landscape':
                        canvas_w, canvas_h = max(base_w, base_h), min(base_w, base_h)
                    elif ori_key == 'portrait':
                        canvas_w, canvas_h = min(base_w, base_h), max(base_w, base_h)
                    else:  # auto
                        if img_w > img_h:
                            canvas_w, canvas_h = max(base_w, base_h), min(base_w, base_h)
                        else:
                            canvas_w, canvas_h = min(base_w, base_h), max(base_w, base_h)

                canvas = Image.new('RGB', (canvas_w, canvas_h), (255, 255, 255))

                # Calculate available printable space
                avail_w = max(canvas_w - (2 * margin_px), 100)
                avail_h = max(canvas_h - (2 * margin_px), 100)

                # Scale image proportionally
                ratio = min(avail_w / img_w, avail_h / img_h)
                scaled_w = int(img_w * ratio)
                scaled_h = int(img_h * ratio)

                resample_method = getattr(Image, 'Resampling', Image).LANCZOS
                scaled_img = img.resize((scaled_w, scaled_h), resample=resample_method)

                pos_x = margin_px + (avail_w - scaled_w) // 2
                pos_y = margin_px + (avail_h - scaled_h) // 2

                canvas.paste(scaled_img, (pos_x, pos_y))

                # Draw page numbers if enabled
                if page_numbers:
                    draw = ImageDraw.Draw(canvas)
                    text = f"Page {idx + 1} of {total_pages}"
                    font_size = max(int(canvas_h * 0.018), 24)
                    try:
                        font = ImageFont.truetype("arial.ttf", font_size)
                    except Exception:
                        font = ImageFont.load_default()
                    
                    bbox = draw.textbbox((0, 0), text, font=font)
                    text_w = bbox[2] - bbox[0]
                    text_h = bbox[3] - bbox[1]

                    tx = (canvas_w - text_w) // 2
                    ty = canvas_h - margin_px - text_h - 20 if margin_px > 30 else canvas_h - text_h - 40
                    ty = max(ty, canvas_h - 80)

                    # Draw subtle background pill behind text
                    draw.rectangle([tx - 12, ty - 6, tx + text_w + 12, ty + text_h + 6], fill=(240, 240, 240, 200))
                    draw.text((tx, ty), text, fill=(60, 60, 60), font=font)

                processed_pages.append(canvas)

        if not processed_pages:
            raise ValueError("Failed to process images for PDF generation.")

        # Save to PDF
        q_val = min(max(int(quality or 90), 10), 100)
        first_page = processed_pages[0]
        first_page.save(
            output_path,
            "PDF",
            resolution=300.0,
            save_all=True,
            append_images=processed_pages[1:],
            quality=q_val
        )
        return output_path

    @staticmethod
    def convert_image_format(input_path, target_format, output_path, rotation=0, quality=90):
        """Convert single image from one format to another (PNG, JPEG, WEBP)."""
        with Image.open(input_path) as img:
            rot_deg = int(rotation or 0) % 360
            if rot_deg != 0:
                img = img.rotate(-rot_deg, expand=True)

            target_format_upper = target_format.upper()
            if target_format_upper in ['JPG', 'JPEG']:
                img = img.convert('RGB')
                img.save(output_path, format='JPEG', quality=int(quality or 90))
            elif target_format_upper == 'WEBP':
                img.save(output_path, format='WEBP', quality=int(quality or 90))
            else:
                img.save(output_path, format=target_format_upper)
        return output_path

    @staticmethod
    def create_converted_zip(image_paths, output_path, rotations=None, target_format='pdf', page_size='a4', orientation='auto', margin_mm=0, quality=90, page_numbers=False):
        """Create a ZIP archive containing individually converted files or PDFs."""
        valid_paths = [p for p in image_paths if os.path.exists(p)]
        if not valid_paths:
            raise ValueError("No valid image files provided.")

        rotations = rotations or [0] * len(valid_paths)
        temp_dir = os.path.dirname(output_path)

        with zipfile.ZipFile(output_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for idx, path in enumerate(valid_paths):
                rot = rotations[idx] if idx < len(rotations) else 0
                base_name = os.path.splitext(os.path.basename(path))[0].replace('upload_', '')
                
                if target_format.lower() == 'pdf':
                    single_out_name = f"{base_name}_p{idx+1}.pdf"
                    single_out_path = os.path.join(temp_dir, f"temp_{idx}_{single_out_name}")
                    ImageConverterService.convert_images_to_pdf(
                        [path], single_out_path, rotations=[rot], page_size=page_size,
                        orientation=orientation, margin_mm=margin_mm, quality=quality, page_numbers=page_numbers
                    )
                else:
                    ext = target_format.lower()
                    if ext == 'jpeg':
                        ext = 'jpg'
                    single_out_name = f"{base_name}_converted.{ext}"
                    single_out_path = os.path.join(temp_dir, f"temp_{idx}_{single_out_name}")
                    ImageConverterService.convert_image_format(path, target_format, single_out_path, rotation=rot, quality=quality)

                zipf.write(single_out_path, arcname=single_out_name)
                if os.path.exists(single_out_path):
                    try:
                        os.remove(single_out_path)
                    except Exception:
                        pass

        return output_path

