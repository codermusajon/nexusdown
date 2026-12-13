"""Download a piece of media and send it to a chat, re-using Telegram file_ids when the same
file was sent before. Every function reports its own progress and errors in the chat."""

import asyncio
import html
import logging
import os
import re

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import FSInputFile, InputMediaPhoto, InputMediaVideo
from aiogram.utils.chat_action import ChatActionSender
from django.conf import settings

from . import keyboards, media, repo, runtime, share, texts

log = logging.getLogger(__name__)

NOISE_RE = re.compile(r'\s*[\(\[][^)\]]*(official|video|audio|lyric|clip|visuali[sz]er|mv|hd|4k)[^)\]]*[\)\]]', re.IGNORECASE)


class Progress:
    """A temporary status message: shown while working, edited into the error, deleted on success."""

    def __init__(self, bot, chat_id, message=None, reply_to=None):
        self.bot, self.chat_id, self.message, self.reply_to = bot, chat_id, message, reply_to

    async def show(self, text):
        try:
            if self.message:
                await self.message.edit_text(text)
            else:
                self.message = await self.bot.send_message(self.chat_id, text, reply_to_message_id=self.reply_to,
                                                             allow_sending_without_reply=True)
        except TelegramBadRequest:
            pass  # "message is not modified" or deleted by the user

    async def fail(self, text):
        if self.message:
            try:
                await self.message.edit_text(text)
                return
            except TelegramBadRequest:
                pass
        await self.bot.send_message(self.chat_id, text)

    async def done(self):
        if self.message:
            try:
                await self.message.delete()
            except TelegramBadRequest:
                pass


def caption(title=None):
    footer = texts.CAPTION_FOOTER.format(bot_username=runtime.bot_username) if runtime.bot_username else ''
    if not title:
        return footer.strip()
    first_line = title.strip().splitlines()[0] if title.strip() else ''
    if len(first_line) > 200:
        first_line = first_line[:197] + '...'
    return f"🎬 {html.escape(first_line)}{footer}"


def split_song_title(title, uploader=''):
    """'Artist - Song (Official Video)' -> ('Artist', 'Song')."""
    clean = NOISE_RE.sub('', title or '').strip()
    if ' - ' in clean:
        artist, song = clean.split(' - ', 1)
        return artist.strip(), song.strip()
    artist = re.sub(r'\s*(- Topic|VEVO|Official)$', '', uploader or '', flags=re.IGNORECASE).strip()
    return artist, clean or 'Audio'


async def _try_cached(send, key):
    """Send by cached file_id; False when there is none or Telegram rejects it."""
    cached = await repo.cached_file(key)
    if not cached:
        return False
    try:
        await send(cached.file_id)
        return True
    except TelegramBadRequest:
        await repo.forget_file(key)
        return False


def _video_key(link, opt, user):
    max_height = None if user.is_premium_active else 1080
    variant = f"item{opt['item']}" if opt['item'] is not None else opt['format_id']
    return repo.cache_key(link['url'], opt['kind'], variant, max_height or 'max'), max_height


def _link_text(template, title, path, **extra):
    return template.format(title=html.escape(title or 'Video'), size=max(1, round(os.path.getsize(path) / runtime.MB)),
                           hours=settings.BOT_LINK_HOURS, limit=runtime.upload_limit_bytes() // runtime.MB, **extra)


async def video(bot, chat_id, user, link, token, opt):
    """One video (or single photo) option of an inspected link. Videos also get a browser link when
    links are on, and one too big for Telegram is given as a link only."""
    result = link['result']
    title = result.get('title')
    key, max_height = _video_key(link, opt, user)
    cap = caption(title)
    is_video = opt['kind'] == 'video'
    links_on = is_video and share.enabled()
    index = next((i for i, o in enumerate(link['options']) if o is opt), None)

    def markup(url=None):
        if not is_video:
            return None
        on_demand = f"k:{token}:{index}" if links_on and not url and index is not None else None
        return keyboards.after_video(token, link_url=url, link_data=on_demand)

    async def send_cached(file_id):
        if opt['kind'] == 'photo':
            await bot.send_photo(chat_id, file_id, caption=cap)
        else:
            earlier = await asyncio.to_thread(share.existing, key) if links_on else None
            url = earlier[1] if earlier else None
            await bot.send_video(chat_id, file_id, caption=cap, reply_markup=markup(url), supports_streaming=True)

    if await _try_cached(send_cached, key):
        await repo.log_download(user, title, link['url'], 'video', opt['label'])
        return True

    progress = Progress(bot, chat_id)
    await progress.show(texts.DOWNLOADING)
    workdir = media.new_workdir()
    url = None
    try:
        async with runtime.heavy_job():
            action = ChatActionSender.upload_photo if opt['kind'] == 'photo' else ChatActionSender.upload_video
            async with action(bot=bot, chat_id=chat_id):
                if opt['kind'] == 'photo':
                    path = await asyncio.to_thread(media.download_direct, opt['url'], workdir, runtime.upload_limit_bytes(), None, 'jpg')
                    msg = await _send_photo_file(bot, chat_id, path, cap)
                    file_id = msg.photo[-1].file_id if msg.photo else msg.document.file_id
                else:
                    limit = runtime.link_limit_bytes() if links_on else runtime.upload_limit_bytes()
                    path = await asyncio.to_thread(media.download_video, link['url'], opt, workdir, max_height, limit)
                    if links_on:
                        path, url = await asyncio.to_thread(share.publish, path, title, key)
                    if os.path.getsize(path) > runtime.upload_limit_bytes():
                        await progress.done()
                        await bot.send_message(chat_id, _link_text(texts.LINK_ONLY, title, path), reply_markup=keyboards.link_button(url))
                        await repo.log_download(user, title, link['url'], 'video', opt['label'],
                                                os.path.getsize(path), result.get('duration'))
                        return True
                    await progress.show(texts.UPLOADING)
                    msg = await _send_video_file(bot, chat_id, path, cap, markup(url), title)
                    file_id = (msg.video or msg.document).file_id
        await repo.remember_file(key, file_id, opt['kind'], title)
        await repo.log_download(user, title, link['url'], 'video', opt['label'],
                                os.path.getsize(path), result.get('duration'))
        await progress.done()
        return True
    except media.TooLarge as exc:
        limit_mb = (runtime.link_limit_bytes() if links_on else runtime.upload_limit_bytes()) // runtime.MB
        await progress.fail(texts.TOO_BIG.format(size=exc.size_mb, limit=limit_mb))
    except Exception:
        log.exception("Video download failed: %s", link['url'])
        if url:  # the upload failed, but the file is ready in the browser
            await progress.fail(texts.LINK_AFTER_FAIL.format(hours=settings.BOT_LINK_HOURS))
            await bot.send_message(chat_id, _link_text(texts.LINK_READY, title, path), reply_markup=keyboards.link_button(url))
        else:
            await progress.fail(texts.DOWNLOAD_FAILED)
    finally:
        media.remove_workdir(workdir)
    return False


async def link_only(bot, chat_id, user, link, opt):
    """A browser link for a video that was sent from Telegram's cache, so no copy was kept."""
    result = link['result']
    title = result.get('title')
    key, max_height = _video_key(link, opt, user)
    earlier = await asyncio.to_thread(share.existing, key)
    if earlier:
        path, url = earlier
        await bot.send_message(chat_id, _link_text(texts.LINK_READY, title, path), reply_markup=keyboards.link_button(url))
        return True
    progress = Progress(bot, chat_id)
    await progress.show(texts.DOWNLOADING)
    workdir = media.new_workdir()
    try:
        async with runtime.heavy_job():
            path = await asyncio.to_thread(media.download_video, link['url'], opt, workdir, max_height, runtime.link_limit_bytes())
            path, url = await asyncio.to_thread(share.publish, path, title, key)
        await progress.done()
        await bot.send_message(chat_id, _link_text(texts.LINK_READY, title, path), reply_markup=keyboards.link_button(url))
        return True
    except media.TooLarge as exc:
        await progress.fail(texts.TOO_BIG.format(size=exc.size_mb, limit=runtime.link_limit_bytes() // runtime.MB))
    except Exception:
        log.exception("Link download failed: %s", link['url'])
        await progress.fail(texts.DOWNLOAD_FAILED)
    finally:
        media.remove_workdir(workdir)
    return False


async def _send_video_file(bot, chat_id, path, cap, markup, title):
    info = await asyncio.to_thread(media.probe, path)
    filename = f"{media.safe_filename(title or 'video')}{os.path.splitext(path)[1].lower() or '.mp4'}"
    if path.lower().endswith('.mp4'):
        return await bot.send_video(
            chat_id, FSInputFile(path, filename=filename), caption=cap, reply_markup=markup,
            duration=int(info['duration']) or None, width=info['width'] or None, height=info['height'] or None,
            supports_streaming=True, request_timeout=runtime.UPLOAD_TIMEOUT)
    return await bot.send_document(chat_id, FSInputFile(path, filename=filename), caption=cap,
                                   reply_markup=markup, request_timeout=runtime.UPLOAD_TIMEOUT)


async def _send_photo_file(bot, chat_id, path, cap):
    # Telegram rejects photos over 10 MB or with odd dimensions; send those as files.
    try:
        if os.path.getsize(path) <= 10 * runtime.MB:
            return await bot.send_photo(chat_id, FSInputFile(path), caption=cap, request_timeout=runtime.UPLOAD_TIMEOUT)
    except TelegramBadRequest:
        pass
    return await bot.send_document(chat_id, FSInputFile(path), caption=cap, request_timeout=runtime.UPLOAD_TIMEOUT)


async def album(bot, chat_id, user, link, items):
    """Carousel posts (Instagram, TikTok photo slides): every item, as media groups of up to 10."""
    result = link['result']
    progress = Progress(bot, chat_id)
    await progress.show(texts.DOWNLOADING)
    workdir = media.new_workdir()
    sent = 0
    try:
        async with runtime.heavy_job():
            async with ChatActionSender.upload_photo(bot=bot, chat_id=chat_id):
                files = []
                for opt in items:
                    item_dir = os.path.join(workdir, f"item{len(files)}")
                    os.makedirs(item_dir)
                    try:
                        if opt['kind'] == 'photo':
                            path = await asyncio.to_thread(media.download_direct, opt['url'], item_dir, runtime.upload_limit_bytes(), None, 'jpg')
                        else:
                            path = await asyncio.to_thread(media.download_video, link['url'], opt, item_dir, 1080, runtime.upload_limit_bytes())
                        files.append((opt['kind'], path))
                    except Exception:
                        log.warning("Carousel item %s failed for %s", opt.get('item'), link['url'], exc_info=True)
                if not files:
                    raise media.DownloadError('no carousel item downloaded')
                await progress.show(texts.UPLOADING)
                for start in range(0, len(files), 10):
                    chunk = files[start:start + 10]
                    group = []
                    for i, (kind, path) in enumerate(chunk):
                        cap = caption(result.get('title')) if start == 0 and i == 0 else None
                        cls = InputMediaVideo if kind == 'video' else InputMediaPhoto
                        group.append(cls(media=FSInputFile(path), caption=cap))
                    if len(group) == 1:
                        kind, path = chunk[0]
                        if kind == 'video':
                            await _send_video_file(bot, chat_id, path, group[0].caption, None, result.get('title'))
                        else:
                            await _send_photo_file(bot, chat_id, path, group[0].caption)
                    else:
                        await bot.send_media_group(chat_id, group, request_timeout=runtime.UPLOAD_TIMEOUT)
                    sent += len(chunk)
        await repo.log_download(user, result.get('title'), link['url'], 'video', f"Albom ({sent} ta)")
        await progress.done()
        return True
    except Exception:
        log.exception("Album failed: %s", link['url'])
        await progress.fail(texts.DOWNLOAD_FAILED)
    finally:
        media.remove_workdir(workdir)
    return False


async def drive_file(bot, chat_id, user, link, opt):
    """A Google Drive / Docs file (or export) as a document."""
    key = repo.cache_key(link['url'], 'file', opt['format_id'])
    cap = caption(opt.get('filename'))

    async def send_cached(file_id):
        await bot.send_document(chat_id, file_id, caption=cap)

    if await _try_cached(send_cached, key):
        await repo.log_download(user, opt.get('filename'), link['url'], 'file', opt['label'])
        return True

    progress = Progress(bot, chat_id)
    await progress.show(texts.DOWNLOADING)
    workdir = media.new_workdir()
    try:
        async with runtime.heavy_job():
            async with ChatActionSender.upload_document(bot=bot, chat_id=chat_id):
                path = await asyncio.to_thread(media.download_direct, opt['url'], workdir, runtime.upload_limit_bytes(),
                                               opt.get('filename'), opt.get('ext'))
                msg = await bot.send_document(chat_id, FSInputFile(path), caption=cap, request_timeout=runtime.UPLOAD_TIMEOUT)
        await repo.remember_file(key, msg.document.file_id, 'document', opt.get('filename'))
        await repo.log_download(user, opt.get('filename'), link['url'], 'file', opt['label'], os.path.getsize(path))
        await progress.done()
        return True
    except media.TooLarge:
        await progress.fail(texts.GDRIVE_LINK.format(limit=runtime.upload_limit_bytes() // runtime.MB, url=html.escape(opt['url'])))
    except Exception:
        log.exception("Drive download failed: %s", link['url'])
        await progress.fail(texts.DOWNLOAD_FAILED)
    finally:
        media.remove_workdir(workdir)
    return False


async def audio(bot, chat_id, user, *, url, title, artist, cache_keys, direct_url=None,
                prefer_direct=False, thumb_url=None, source_url=None):
    """Audio of `url` as MP3 with title/artist tags. cache_keys: checked in order, all remembered."""
    footer = caption()

    async def send_cached(file_id):
        await bot.send_audio(chat_id, file_id, caption=footer)

    for key in cache_keys:
        if await _try_cached(send_cached, key):
            await repo.log_download(user, f"{artist} - {title}" if artist else title, source_url or url, 'audio', 'MP3')
            return True

    progress = Progress(bot, chat_id)
    await progress.show(texts.DOWNLOADING)
    workdir = media.new_workdir()
    try:
        async with runtime.heavy_job():
            async with ChatActionSender.upload_voice(bot=bot, chat_id=chat_id):
                path = await asyncio.to_thread(media.download_audio, url, workdir, runtime.upload_limit_bytes(),
                                               title, artist, direct_url, prefer_direct)
                thumb = await asyncio.to_thread(media.make_thumbnail, thumb_url, workdir) if thumb_url else None
                info = await asyncio.to_thread(media.probe, path)
                filename = media.safe_filename(f"{artist} - {title}" if artist else title, 'audio') + os.path.splitext(path)[1]
                msg = await bot.send_audio(
                    chat_id, FSInputFile(path, filename=filename), caption=footer, title=(title or '')[:64] or None,
                    performer=(artist or '')[:64] or None, duration=int(info['duration']) or None,
                    thumbnail=FSInputFile(thumb) if thumb else None, request_timeout=runtime.UPLOAD_TIMEOUT)
        file_id = (msg.audio or msg.document).file_id
        for key in cache_keys:
            await repo.remember_file(key, file_id, 'audio', f"{artist} - {title}" if artist else title)
        await repo.log_download(user, f"{artist} - {title}" if artist else title, source_url or url, 'audio', 'MP3',
                                os.path.getsize(path), info['duration'])
        await progress.done()
        return True
    except media.TooLarge as exc:
        await progress.fail(texts.TOO_BIG.format(size=exc.size_mb, limit=runtime.upload_limit_bytes() // runtime.MB))
    except Exception:
        log.exception("Audio download failed: %s", url)
        await progress.fail(texts.DOWNLOAD_FAILED)
    finally:
        media.remove_workdir(workdir)
    return False


async def send_track(bot, chat_id, track_info, token, reply_to=None):
    """The Shazam result card: cover, title, artist, album... and an MP3 button."""
    lines = texts.TRACK.format(title=html.escape(track_info['title']), artist=html.escape(track_info['artist'] or '—'))
    if track_info.get('album'):
        lines += texts.TRACK_ALBUM.format(album=html.escape(track_info['album']))
    if track_info.get('year'):
        lines += texts.TRACK_YEAR.format(year=html.escape(track_info['year']))
    if track_info.get('genre'):
        lines += texts.TRACK_GENRE.format(genre=html.escape(track_info['genre']))
    lines += caption() and f"\n\n{caption()}"
    markup = keyboards.track(token, track_info)
    if track_info.get('cover'):
        try:
            return await bot.send_photo(chat_id, track_info['cover'], caption=lines, reply_markup=markup,
                                        reply_to_message_id=reply_to, allow_sending_without_reply=True)
        except TelegramBadRequest:
            pass
    return await bot.send_message(chat_id, lines, reply_markup=markup, reply_to_message_id=reply_to, allow_sending_without_reply=True)
