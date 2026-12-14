from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from asgiref.sync import sync_to_async

from telegram_bot.models import AppLoginCode
from .. import keyboards, texts

router = Router(name='app_account')
router.message.filter(F.chat.type == 'private')


async def send_code(message, user, refresh=False):
    if user.is_banned or message.chat.id != user.telegram_id:
        return
    try:
        issued = await sync_to_async(AppLoginCode.issue)(user)
    except PermissionError:
        return
    except RuntimeError:
        await message.answer(texts.APP_CODE_FAILED)
        return
    text = texts.APP_CODE.format(code=issued.code)
    markup = keyboards.app_code(refresh=True)
    if refresh:
        try:
            await message.edit_text(text, reply_markup=markup)
            return
        except TelegramBadRequest:
            # Telegram may no longer allow editing an old message.
            pass
    await message.answer(text, reply_markup=markup, protect_content=True)


@router.message(Command('code'))
@router.message(F.text == texts.BTN_APP_CODE)
async def app_code(message: Message, user):
    await send_code(message, user)


@router.callback_query(F.data.in_({'app:code', 'app:refresh'}), F.message.chat.type == 'private')
async def code_callback(callback: CallbackQuery, user):
    await callback.answer()
    if isinstance(callback.message, Message):
        await send_code(callback.message, user, refresh=callback.data == 'app:refresh')
