"""Shazam (song recognition) and music search."""

import asyncio
import html
import logging
import os

from aiogram import F, Router
from aiogram.filters import or_f
from aiogram.types import CallbackQuery, Message
from aiogram.utils.chat_action import ChatActionSender
from django.conf import settings

from .. import delivery, keyboards, media, repo, runtime, store, texts
from ..shazam import recognizer
from .links import downloads_throttled

log = logging.getLogger(__name__)

router = Router(name='music')
router.message.filter(F.chat.type == 'private')

AUDIO_VIDEO_MIME_PREFIXES = ('audio/', 'video/')


def is_media_document(message: Message):
    doc = message.document
    return bool(doc and (doc.mime_type or '').startswith(AUDIO_VIDEO_MIME_PREFIXES))


def shazam_throttled(user):
    return not user.is_premium_active and store.limiter.hit(f"sz:{user.telegram_id}", settings.BOT_SHAZAM_PER_HOUR)


async def recognize_and_reply(bot, chat_id, user, progress, get_source, reply_to=None):
    """Download the audio with `get_source(workdir) -> path`, run Shazam, post the result card."""
    workdir = media.new_workdir()
    try:
        async with runtime.heavy_job():
            async with ChatActionSender.record_voice(bot=bot, chat_id=chat_id):
                path = await get_source(workdir)
                track = await recognizer.recognize_file(path)
        if not track:
            await progress.fail(texts.NOT_RECOGNIZED)
            return None
        await repo.count_shazam(user)
        await progress.done()
        await delivery.send_track(bot, chat_id, track, store.songs.put({'track': track}), reply_to=reply_to)
        return track
    except media.TooLarge:
        await progress.fail(texts.FILE_TOO_BIG_FOR_BOT.format(limit=runtime.upload_limit_bytes() // runtime.MB))
    except Exception:
        log.exception("Shazam failed")
        await progress.fail(texts.NOT_RECOGNIZED)
    finally:
        media.remove_workdir(workdir)
    return None


@router.message(or_f(F.voice, F.audio, F.video, F.video_note, is_media_document))
async def on_media(message: Message, user, bot):
    obj = message.voice or message.audio or message.video or message.video_note or message.document
    if obj.file_size and obj.file_size > runtime.file_download_limit_bytes():
        await message.reply(texts.FILE_TOO_BIG_FOR_BOT.format(limit=settings.BOT_FILE_DOWNLOAD_LIMIT_MB))
        return
    if shazam_throttled(user):
        await message.reply(texts.THROTTLED)
        return
    if not store.busy.try_acquire(user.telegram_id):
        await message.reply(texts.BUSY)
        return
    try:
        progress = delivery.Progress(bot, message.chat.id, reply_to=message.message_id)
        await progress.show(texts.RECOGNIZING)

        async def source(workdir):
            path = os.path.join(workdir, 'input')
            await bot.download(obj, destination=path, timeout=180)
            return path

        await recognize_and_reply(bot, message.chat.id, user, progress, source, reply_to=message.message_id)
    finally:
        store.busy.release(user.telegram_id)


@router.callback_query(F.data.startswith('z:'))
async def on_link_shazam(callback: CallbackQuery, user, bot):
    """Shazam the music of an inspected link (button under the format picker or a sent video)."""
    token = (callback.data or '').split(':', 1)[1]
    link = store.links.get(token)
    sent_video = getattr(callback.message, 'video', None)
    if not link and not sent_video:
        await callback.answer(texts.EXPIRED, show_alert=True)
        return
    if shazam_throttled(user):
        await callback.answer(texts.THROTTLED, show_alert=True)
        return
    if not store.busy.try_acquire(user.telegram_id):
        await callback.answer(texts.BUSY, show_alert=True)
        return
    await callback.answer(texts.RECOGNIZING)
    chat_id = callback.message.chat.id
    try:
        progress = delivery.Progress(bot, chat_id)
        await progress.show(texts.RECOGNIZING)

        async def source(workdir):
            if link:
                result = link['result']
                return await asyncio.to_thread(
                    media.download_audio, link['url'], workdir, runtime.upload_limit_bytes(),
                    None, None, result.get('audio_url'), media.uses_direct_audio(result))
            # The buttons outlived the stored link (bot restart): use the video already in the chat.
            if sent_video.file_size and sent_video.file_size > runtime.file_download_limit_bytes():
                raise media.TooLarge(sent_video.file_size)
            path = os.path.join(workdir, 'input.mp4')
            await bot.download(sent_video, destination=path, timeout=180)
            return path

        await recognize_and_reply(bot, chat_id, user, progress, source)
    finally:
        store.busy.release(user.telegram_id)


@router.callback_query(F.data.startswith('m:'))
async def on_track_mp3(callback: CallbackQuery, user, bot):
    """MP3 of a song Shazam found: look it up on YouTube and send the audio."""
    data = store.songs.get((callback.data or '').split(':', 1)[1])
    if not data or 'track' not in data:
        await callback.answer(texts.EXPIRED, show_alert=True)
        return
    track = data['track']
    song_key = repo.cache_key('song', track.get('isrc') or f"{track['artist']} - {track['title']}".lower())
    if downloads_throttled(user):
        await callback.answer(texts.THROTTLED, show_alert=True)
        return
    if not store.busy.try_acquire(user.telegram_id):
        await callback.answer(texts.BUSY, show_alert=True)
        return
    await callback.answer(texts.DOWNLOADING)
    chat_id = callback.message.chat.id
    try:
        cached = await repo.cached_file(song_key)
        if cached:
            await delivery.audio(bot, chat_id, user, url='', title=track['title'], artist=track['artist'],
                                 cache_keys=[song_key], source_url=track.get('shazam_url'))
            return
        quota = await repo.quota(user)
        if repo.quota_exceeded(quota):
            await bot.send_message(chat_id, texts.LIMIT_REACHED.format(limit=quota['limit']))
            return
        query = f"{track['artist']} - {track['title']}" if track['artist'] else track['title']
        results = await asyncio.to_thread(media.search_youtube, query, 1)
        if not results:
            await bot.send_message(chat_id, texts.SONG_NOT_FOUND_ON_YT)
            return
        await repo.consume_quota(user)
        await delivery.audio(
            bot, chat_id, user, url=results[0]['url'], title=track['title'], artist=track['artist'],
            cache_keys=[song_key, repo.cache_key('yt-audio', results[0]['id'])], thumb_url=track.get('cover'),
            source_url=results[0]['url'])
    finally:
        store.busy.release(user.telegram_id)


@router.callback_query(F.data.startswith('y:'))
async def on_search_pick(callback: CallbackQuery, user, bot):
    parts = (callback.data or '').split(':')
    data = store.songs.get(parts[1]) if len(parts) == 3 else None
    try:
        item = data['results'][int(parts[2])] if data else None
    except (KeyError, IndexError, ValueError):
        item = None
    if not item:
        await callback.answer(texts.EXPIRED, show_alert=True)
        return
    if downloads_throttled(user):
        await callback.answer(texts.THROTTLED, show_alert=True)
        return
    if not store.busy.try_acquire(user.telegram_id):
        await callback.answer(texts.BUSY, show_alert=True)
        return
    await callback.answer(texts.DOWNLOADING)
    artist, title = delivery.split_song_title(item['title'], item['uploader'])
    try:
        await delivery.audio(
            bot, callback.message.chat.id, user, url=item['url'], title=title, artist=artist,
            cache_keys=[repo.cache_key('yt-audio', item['id'])],
            thumb_url=f"https://i.ytimg.com/vi/{item['id']}/hqdefault.jpg")
    finally:
        store.busy.release(user.telegram_id)


@router.message(F.text & ~F.text.startswith('/'))
async def on_search(message: Message, user):
    query = ' '.join(message.text.split())[:100]
    if len(query) < 2:
        await message.reply(texts.QUERY_TOO_SHORT)
        return
    quota = await repo.quota(user)
    if repo.quota_exceeded(quota):
        await message.reply(texts.LIMIT_REACHED.format(limit=quota['limit']))
        return
    if not store.busy.try_acquire(user.telegram_id):
        await message.reply(texts.BUSY)
        return
    try:
        status = await message.reply(texts.SEARCHING)
        try:
            results = await asyncio.to_thread(media.search_youtube, query, 8)
        except Exception:
            log.exception("Search failed: %s", query)
            results = []
        if not results:
            await status.edit_text(texts.SEARCH_EMPTY.format(query=html.escape(query)))
            return
        await repo.consume_quota(user)
        token = store.songs.put({'results': results})
        lines = '\n'.join(
            f"<b>{i + 1}.</b> {html.escape(r['title'][:70])} <i>({media.format_duration(r['duration'])})</i>"
            for i, r in enumerate(results))
        await status.edit_text(texts.SEARCH_RESULTS.format(query=html.escape(query), lines=lines),
                               reply_markup=keyboards.search_results(token, len(results)))
    finally:
        store.busy.release(user.telegram_id)
