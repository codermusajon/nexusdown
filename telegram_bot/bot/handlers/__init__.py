from aiogram import F, Router
from aiogram.types import Message

from .. import texts
from . import account, admin, common, links, music, pdf

fallback = Router(name='fallback')


@fallback.message(F.chat.type == 'private')
async def unknown(message: Message):
    await message.answer(texts.UNKNOWN)


# Order matters: links before PDF (a photo whose caption is a link is a link) and before
# music (any other text is a song search); the fallback answers whatever is left.
routers = [account.router, admin.router, common.router, links.router, pdf.router, music.router, fallback]
