"""Images -> PDF: collect the photos a user sends, then build one PDF on request."""

import asyncio
import logging
import os

from aiogram import F, Router
from aiogram.filters import or_f
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, FSInputFile, Message
from aiogram.utils.chat_action import ChatActionSender
from django.conf import settings
from django.utils import timezone

from .. import delivery, keyboards, media, repo, runtime, store, texts

log = logging.getLogger(__name__)

router = Router(name='pdf')
router.message.filter(F.chat.type == 'private')

MAX_IMAGES = 50
IMAGE_MIME_TYPES = {'image/jpeg', 'image/png', 'image/webp', 'image/bmp', 'image/gif', 'image/tiff'}
STATUS_DELAY = 1.0  # an album arrives as separate messages; answer once per burst


def is_image_document(message: Message):
    return bool(message.document and (message.document.mime_type or '').lower() in IMAGE_MIME_TYPES)


@router.message(or_f(F.photo, is_image_document))
async def on_image(message: Message, user, bot):
    session = store.pdf_sessions.get(user.telegram_id, create=True)
    if len(session.files) >= MAX_IMAGES:
        await message.reply(texts.PDF_MAX.format(max=MAX_IMAGES))
        return
    file = message.photo[-1] if message.photo else message.document
    if file.file_size and file.file_size > runtime.file_download_limit_bytes():
        await message.reply(texts.FILE_TOO_BIG_FOR_BOT.format(limit=settings.BOT_FILE_DOWNLOAD_LIMIT_MB))
        return
    session.files.append(file.file_id)
    session.version += 1
    asyncio.create_task(_refresh_status(bot, message.chat.id, user.telegram_id, session.version))


async def _refresh_status(bot, chat_id, user_id, version):
    await asyncio.sleep(STATUS_DELAY)
    session = store.pdf_sessions.get(user_id)
    if not session or session.version != version:
        return  # more images arrived meanwhile; the newest task answers
    old = session.status_message_id
    msg = await bot.send_message(chat_id, texts.PDF_COLLECTED.format(count=len(session.files)),
                                 reply_markup=keyboards.pdf_actions())
    session.status_message_id = msg.message_id
    if old:
        try:
            await bot.delete_message(chat_id, old)
        except TelegramBadRequest:
            pass


@router.callback_query(F.data.startswith('pdf:'))
async def on_pdf_action(callback: CallbackQuery, user, bot):
    action = callback.data.split(':', 1)[1]
    chat_id = callback.message.chat.id
    if action == 'clear':
        store.pdf_sessions.drop(user.telegram_id)
        await callback.answer()
        try:
            await callback.message.edit_text(texts.PDF_CLEARED)
        except TelegramBadRequest:
            pass
        return

    session = store.pdf_sessions.get(user.telegram_id)
    if not session or not session.files:
        await callback.answer(texts.PDF_EMPTY, show_alert=True)
        return
    if not user.is_premium_active and store.limiter.hit(f"pdf:{user.telegram_id}", settings.CONVERSIONS_PER_HOUR_USER):
        await callback.answer(texts.THROTTLED, show_alert=True)
        return
    if not store.busy.try_acquire(user.telegram_id):
        await callback.answer(texts.BUSY, show_alert=True)
        return
    await callback.answer()
    file_ids = list(session.files)
    store.pdf_sessions.drop(user.telegram_id)
    page_size = 'fit' if action == 'fit' else 'a4'
    progress = delivery.Progress(bot, chat_id, message=callback.message)
    await progress.show(texts.PDF_MAKING)
    workdir = media.new_workdir()
    try:
        async with runtime.heavy_job():
            async with ChatActionSender.upload_document(bot=bot, chat_id=chat_id):
                paths = []
                for i, file_id in enumerate(file_ids):
                    path = os.path.join(workdir, f"img_{i:03d}")
                    await bot.download(file_id, destination=path, timeout=120)
                    paths.append(path)
                name = f"NexusDown_{timezone.localtime().strftime('%Y-%m-%d_%H-%M')}.pdf"
                out = os.path.join(workdir, name)
                await asyncio.to_thread(media.make_pdf, paths, out, page_size)
                if os.path.getsize(out) > runtime.upload_limit_bytes():
                    raise media.TooLarge(os.path.getsize(out))
                await bot.send_document(chat_id, FSInputFile(out, filename=name),
                                        caption=f"📄 {len(paths)} sahifa\n{delivery.caption()}",
                                        request_timeout=runtime.UPLOAD_TIMEOUT)
        await repo.log_download(user, name, '', 'image_pdf', f"PDF ({len(paths)})", os.path.getsize(out))
        await progress.done()
    except media.TooLarge as exc:
        await progress.fail(texts.TOO_BIG.format(size=exc.size_mb, limit=runtime.upload_limit_bytes() // runtime.MB))
    except Exception:
        log.exception("PDF failed")
        await progress.fail(texts.PDF_FAILED)
    finally:
        media.remove_workdir(workdir)
        store.busy.release(user.telegram_id)
