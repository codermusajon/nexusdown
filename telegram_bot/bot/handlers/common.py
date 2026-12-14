import html
from pathlib import Path

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import FSInputFile, Message
from django.conf import settings
from django.utils import timezone

from .. import keyboards, repo, store, texts

router = Router(name='common')
router.message.filter(F.chat.type == 'private')

WELCOME_IMAGE = Path(__file__).resolve().parents[2] / 'assets' / 'welcome.jpg'

MEDIA_TYPE_ICONS = {'video': '🎬', 'audio': '🎵', 'file': '📄', 'image_pdf': '📄'}


@router.message(CommandStart())
async def start(message: Message):
    """Welcome banner with the greeting as its caption (plain text if the image is missing)."""
    text = texts.START.format(name=html.escape(message.from_user.first_name or ''))
    if WELCOME_IMAGE.exists():
        # Uploaded once, then re-sent by file_id; replacing the file changes the key.
        key = repo.cache_key('welcome', WELCOME_IMAGE.stat().st_mtime_ns)
        cached = await repo.cached_file(key)
        try:
            if cached:
                await message.answer_photo(cached.file_id, caption=text, reply_markup=keyboards.app_code())
            else:
                sent = await message.answer_photo(FSInputFile(WELCOME_IMAGE), caption=text, reply_markup=keyboards.app_code())
                await repo.remember_file(key, sent.photo[-1].file_id, 'photo', 'welcome')
            return
        except TelegramBadRequest:
            if cached:
                await repo.forget_file(key)
    await message.answer(text, reply_markup=keyboards.app_code())


@router.message(Command('help'))
async def help_(message: Message):
    await message.answer(texts.HELP.format(limit=await repo.free_limit(), support=settings.BOT_SUPPORT_USERNAME))


@router.message(Command('premium'))
async def premium(message: Message, user):
    await message.answer(texts.PREMIUM_INFO.format(support=settings.BOT_SUPPORT_USERNAME, tg_id=user.telegram_id))


@router.message(Command('me'))
async def me(message: Message, user):
    q = await repo.quota(user)
    if user.is_premium_active:
        status = (texts.STATUS_PREMIUM_UNTIL.format(date=timezone.localtime(user.premium_expires_at).strftime('%d.%m.%Y'))
                  if user.premium_expires_at and not user.is_admin else texts.STATUS_PREMIUM)
    else:
        status = texts.STATUS_FREE
    await message.answer(texts.ME.format(
        tg_id=user.telegram_id, status=status, used=q['used'],
        limit=q['limit'] if q['limit'] is not None else texts.UNLIMITED,
        downloads=user.downloads_count, shazam=user.shazam_count), reply_markup=keyboards.app_code())


@router.message(Command('history'))
async def history(message: Message, user):
    records = await repo.history(user, 10)
    if not records:
        await message.answer(texts.HISTORY_EMPTY)
        return
    lines = []
    for r in records:
        icon = MEDIA_TYPE_ICONS.get(r.media_type, '📥')
        when = timezone.localtime(r.created_at).strftime('%d.%m %H:%M')
        title = html.escape((r.title or '')[:60])
        if r.original_url.startswith(('http://', 'https://')):
            title = f'<a href="{html.escape(r.original_url, quote=True)}">{title}</a>'
        lines.append(f"{icon} {title}\n     <i>{html.escape(r.format_label)} · {when}</i>")
    await message.answer(texts.HISTORY_TITLE + '\n'.join(lines))


@router.message(Command('cancel'))
async def cancel(message: Message, user):
    store.pdf_sessions.drop(user.telegram_id)
    await message.answer(texts.CANCELLED)
