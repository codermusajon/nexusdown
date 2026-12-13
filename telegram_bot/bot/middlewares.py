from aiogram import BaseMiddleware
from django.conf import settings

from . import repo


class UserMiddleware(BaseMiddleware):
    """Registers/refreshes the TelegramUser behind every update and hands it to handlers as `user`.
    Updates from banned users are dropped (admins can't be banned)."""

    async def __call__(self, handler, event, data):
        tg_user = data.get('event_from_user')
        if tg_user is None or tg_user.is_bot:
            return await handler(event, data)
        user = await repo.touch_user(tg_user)
        if user.is_banned and tg_user.id not in settings.BOT_ADMIN_IDS:
            return None
        data['user'] = user
        return await handler(event, data)
