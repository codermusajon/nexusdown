"""Builds the aiogram Bot/Dispatcher and runs long polling (python manage.py runbot)."""

import logging
import os
import shutil
import time

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import BotCommand, BotCommandScopeChat, ErrorEvent
from django.conf import settings

from . import runtime, share
from .handlers import routers
from .middlewares import UserMiddleware
from .shazam import recognizer

log = logging.getLogger(__name__)

COMMANDS = [
    BotCommand(command='start', description='Botni ishga tushirish'),
    BotCommand(command='code', description='Ilovaga kirish kodi'),
    BotCommand(command='help', description='Yordam'),
    BotCommand(command='me', description='Limit va maqomim'),
    BotCommand(command='history', description='Oxirgi yuklashlar'),
    BotCommand(command='premium', description='Premium haqida'),
    BotCommand(command='cancel', description='Bekor qilish'),
]
# Shown only in the admins' own chats with the bot.
ADMIN_COMMANDS = COMMANDS + [
    BotCommand(command='admin', description='Admin buyruqlari'),
    BotCommand(command='stats', description='Statistika'),
    BotCommand(command='premium_add', description='Premium berish (akkaunt tanlash)'),
    BotCommand(command='premium_del', description='Premiumni olish (akkaunt tanlash)'),
    BotCommand(command='setlimit', description='Bepul kunlik limit'),
    BotCommand(command='broadcast', description='Xabarga reply qilib hammaga yuborish'),
]


def build_bot(token=None):
    session = None
    if settings.TELEGRAM_API_SERVER:
        session = AiohttpSession(api=TelegramAPIServer.from_base(settings.TELEGRAM_API_SERVER, is_local=True))
    return Bot(
        token=token or settings.BOT_TOKEN,
        session=session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML, link_preview_is_disabled=True),
    )


def build_dispatcher():
    dp = Dispatcher()
    dp.update.outer_middleware(UserMiddleware())
    dp.include_routers(*routers)
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)
    dp.errors.register(on_error)
    return dp


def _clean_stale_workdirs(max_age_seconds=3600):
    """Job folders left behind by a crash or a kill."""
    root = settings.BOT_WORK_DIR
    if not os.path.isdir(root):
        return
    cutoff = time.time() - max_age_seconds
    for entry in os.scandir(root):
        if entry.is_dir() and entry.stat().st_mtime < cutoff:
            shutil.rmtree(entry.path, ignore_errors=True)


async def on_startup(bot: Bot):
    me = await bot.get_me()
    runtime.bot_username = me.username or ''
    await bot.set_my_commands(COMMANDS)
    for admin_id in settings.BOT_ADMIN_IDS:
        try:
            await bot.set_my_commands(ADMIN_COMMANDS, scope=BotCommandScopeChat(chat_id=admin_id))
        except TelegramBadRequest:
            log.warning("Admin %s has not started the bot yet; admin menu not set", admin_id)
    _clean_stale_workdirs()
    share.purge(force=True)
    log.info("Bot @%s started (upload limit %s MB, %s parallel jobs)",
             runtime.bot_username, settings.BOT_UPLOAD_LIMIT_MB, settings.BOT_MAX_JOBS)


async def on_shutdown():
    await recognizer.close()


async def on_error(event: ErrorEvent):
    log.error("Unhandled error while processing update %s", event.update.update_id, exc_info=event.exception)
    return True


async def run_polling():
    bot = build_bot()
    dp = build_dispatcher()
    await bot.delete_webhook(drop_pending_updates=False)
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
