"""Links: inspect with the website's YtDlpService, then send the media or offer a format picker."""

import asyncio
import html
import logging
from urllib.parse import urlparse

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, Message
from django.conf import settings

from downloader.services import YtDlpService

from .. import delivery, keyboards, media, repo, runtime, share, store, texts

log = logging.getLogger(__name__)

router = Router(name='links')
router.message.filter(F.chat.type == 'private')

YOUTUBE_HOSTS = ('youtube.com', 'youtu.be')


def has_url(message: Message):
    return bool(media.extract_url(message.text or message.caption or ''))


def is_youtube(url):
    host = (urlparse(url).hostname or '').lower()
    return any(host == h or host.endswith('.' + h) for h in YOUTUBE_HOSTS)


def best_auto_video(options):
    """The video a non-YouTube link sends right away: the highest quality that is allowed and fits."""
    usable = [o for o in options if o['kind'] == 'video' and not o['locked'] and not o['too_big']]
    return max(usable, key=lambda o: o['height']) if usable else None


def card_text(result):
    title = html.escape((result.get('title') or 'Media').strip().splitlines()[0][:200])
    meta = []
    if result.get('uploader'):
        meta.append(f"👤 {html.escape(str(result['uploader']))}")
    if result.get('duration'):
        meta.append(f"⏱ {media.format_duration(result['duration'])}")
    return f"🎬 <b>{title}</b>\n" + (' · '.join(meta) + '\n' if meta else '') + f"\n{texts.CHOOSE_FORMAT}"


def downloads_throttled(user):
    return not user.is_premium_active and store.limiter.hit(
        f"dl:{user.telegram_id}", settings.DOWNLOADS_PER_HOUR_USER)


@router.message(has_url)
async def on_link(message: Message, user, bot):
    url = media.normalize_url(media.extract_url(message.text or message.caption))
    if not await asyncio.to_thread(media.is_safe_url, url):
        await message.reply(texts.BAD_URL)
        return
    quota = await repo.quota(user)
    if repo.quota_exceeded(quota):
        await message.reply(texts.LIMIT_REACHED.format(limit=quota['limit']))
        return
    if not store.busy.try_acquire(user.telegram_id):
        await message.reply(texts.BUSY)
        return
    try:
        await handle_link(message, user, bot, url)
    finally:
        store.busy.release(user.telegram_id)


async def handle_link(message, user, bot, url):
    status = await message.reply(texts.INSPECTING)
    result = await asyncio.to_thread(YtDlpService.inspect_url, url)
    if result.get('status') != 'success':
        await status.edit_text(texts.INSPECT_FAILED.format(error=html.escape(str(result.get('error') or texts.NOTHING_FOUND))))
        return

    limit = runtime.upload_limit_bytes()
    options = media.build_options(result, user.is_premium_active, limit)
    if not options and not result.get('audio_url'):
        await status.edit_text(texts.NOTHING_FOUND)
        return
    await repo.consume_quota(user)
    link = {'url': url, 'result': result, 'options': options}
    token = store.links.put(link)
    chat_id = message.chat.id

    if result.get('files'):  # Google Drive / Docs
        text = texts.GDRIVE_CHOOSE.format(title=html.escape(result.get('title') or ''), kind=html.escape(result.get('uploader') or ''))
        await status.edit_text(text, reply_markup=keyboards.files(token, options, limit // runtime.MB))
        return

    items = media.carousel_items(options)
    if len(items) > 1:
        await status.delete()
        await delivery.album(bot, chat_id, user, link, items)
        return

    videos = [o for o in options if o['kind'] == 'video']
    photos = [o for o in options if o['kind'] == 'photo']
    if not videos and photos:  # a single photo post
        await status.delete()
        await delivery.video(bot, chat_id, user, link, token, max(photos, key=lambda o: o['height']))
        return

    auto = best_auto_video(items or options) if not is_youtube(url) else None
    if auto:
        await status.delete()
        await delivery.video(bot, chat_id, user, link, token, auto)
        return

    # YouTube, or nothing that can be sent automatically: let the user pick.
    markup = keyboards.formats(token, options, limit // runtime.MB, with_audio=True)
    text = card_text(result)
    await status.delete()
    thumbnail = result.get('thumbnail')
    if thumbnail and thumbnail.startswith('http'):
        try:
            await message.answer_photo(thumbnail, caption=text, reply_markup=markup)
            return
        except TelegramBadRequest:
            pass
    await message.answer(text, reply_markup=markup)


async def _parse(callback: CallbackQuery, with_index=True):
    parts = (callback.data or '').split(':')
    link = store.links.get(parts[1]) if len(parts) > 1 else None
    if not link:
        await callback.answer(texts.EXPIRED, show_alert=True)
        return None, None, None
    if not with_index:
        return parts[1], link, None
    try:
        opt = link['options'][int(parts[2])]
    except (IndexError, ValueError):
        await callback.answer(texts.EXPIRED, show_alert=True)
        return None, None, None
    return parts[1], link, opt


async def _guard(callback, user):
    """Throttle + one job per user; answers the callback either way. True when the job may run."""
    if downloads_throttled(user):
        await callback.answer(texts.THROTTLED, show_alert=True)
        return False
    if not store.busy.try_acquire(user.telegram_id):
        await callback.answer(texts.BUSY, show_alert=True)
        return False
    await callback.answer(texts.DOWNLOADING)
    return True


@router.callback_query(F.data.startswith('v:'))
async def on_video_option(callback: CallbackQuery, user, bot):
    token, link, opt = await _parse(callback)
    if not link:
        return
    if opt['locked'] and not user.is_premium_active:
        await callback.answer(texts.PREMIUM_ONLY_ALERT, show_alert=True)
        return
    if opt['too_big'] and (not share.enabled() or (opt['size'] or 0) > runtime.link_limit_bytes()):
        limit = runtime.link_limit_bytes() if share.enabled() else runtime.upload_limit_bytes()
        await callback.answer(texts.TOO_BIG_ALERT.format(limit=limit // runtime.MB), show_alert=True)
        return
    if not await _guard(callback, user):
        return
    try:
        await delivery.video(bot, callback.message.chat.id, user, link, token, opt)
    finally:
        store.busy.release(user.telegram_id)


@router.callback_query(F.data.startswith('k:'))
async def on_make_link(callback: CallbackQuery, user, bot):
    token, link, opt = await _parse(callback)
    if not link:
        return
    if not share.enabled():
        await callback.answer(texts.EXPIRED, show_alert=True)
        return
    if not await _guard(callback, user):
        return
    try:
        await delivery.link_only(bot, callback.message.chat.id, user, link, opt)
    finally:
        store.busy.release(user.telegram_id)


@router.callback_query(F.data.startswith('f:'))
async def on_drive_file(callback: CallbackQuery, user, bot):
    token, link, opt = await _parse(callback)
    if not link:
        return
    if not await _guard(callback, user):
        return
    try:
        await delivery.drive_file(bot, callback.message.chat.id, user, link, opt)
    finally:
        store.busy.release(user.telegram_id)


@router.callback_query(F.data.startswith('a:'))
async def on_link_audio(callback: CallbackQuery, user, bot):
    token, link, _ = await _parse(callback, with_index=False)
    if not link:
        return
    if not await _guard(callback, user):
        return
    result = link['result']
    artist, title = delivery.split_song_title(result.get('title') or 'Audio', result.get('uploader') or '')
    try:
        await delivery.audio(
            bot, callback.message.chat.id, user, url=link['url'], title=title, artist=artist,
            cache_keys=[repo.cache_key(link['url'], 'audio')], direct_url=result.get('audio_url'),
            prefer_direct=media.uses_direct_audio(result), thumb_url=result.get('thumbnail'))
    finally:
        store.busy.release(user.telegram_id)
