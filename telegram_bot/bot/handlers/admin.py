"""Admin commands, available to the Telegram ids in BOT_ADMIN_IDS."""

import asyncio
import html
import logging

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.filters import Command, CommandObject
from aiogram.types import (CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton,
                           KeyboardButtonRequestUsers, Message, ReplyKeyboardMarkup, ReplyKeyboardRemove)
from django.conf import settings
from django.utils import timezone

from .. import repo, store

log = logging.getLogger(__name__)

router = Router(name='admin')


def is_admin(event: Message | CallbackQuery):
    # Read at call time, not import time, so changing BOT_ADMIN_IDS needs no code reload.
    return bool(event.from_user and event.from_user.id in settings.BOT_ADMIN_IDS)


router.message.filter(is_admin)
router.callback_query.filter(is_admin)

ADMIN_HELP = (
    "🛠 <b>Admin buyruqlari</b>\n\n"
    "/stats — statistika\n"
    "👑 <b>Premium</b>: pastdagi tugmani bosing, akkauntni tanlang, keyin muddatni tanlang.\n"
    "Yoki: /premium_add @username [kun], /premium_del @username\n"
    "(@username faqat botdan foydalangan odamlar uchun ishlaydi)\n\n"
    "/ban @username, /unban @username — bloklash\n"
    "/setlimit &lt;son&gt; — bepul foydalanuvchilarning kunlik limiti\n"
    "/broadcast — biror xabarga javob (reply) qilib yozing, hammaga yuboriladi"
)


def _args(command: CommandObject):
    return (command.args or '').split()


def _parse_id(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


async def _resolve(value):
    """Telegram id from "12345" or "@username" (the latter only for people who have used the bot)."""
    if value and value.startswith('@'):
        user = await repo.find_user_by_username(value)
        return user.telegram_id if user else None
    return _parse_id(value)


# --- account picker (Telegram's own "choose a user" window; no ids to type) -------------------------

PICK_GIVE, PICK_TAKE = 1, 2
BTN_GIVE = "👑 Premium berish"
BTN_TAKE = "➖ Premiumni olish"
BTN_CLOSE = "✖️ Menyuni yopish"
PERIODS = [(7, "7 kun"), (30, "1 oy"), (90, "3 oy"), (365, "1 yil"), (0, "♾ Muddatsiz")]


def _pick_button(text, request_id):
    return KeyboardButton(text=text, request_users=KeyboardButtonRequestUsers(
        request_id=request_id, user_is_bot=False, max_quantity=1, request_name=True, request_username=True))


def admin_menu():
    return ReplyKeyboardMarkup(
        keyboard=[[_pick_button(BTN_GIVE, PICK_GIVE), _pick_button(BTN_TAKE, PICK_TAKE)],
                  [KeyboardButton(text=BTN_CLOSE)]],
        resize_keyboard=True, input_field_placeholder="Akkauntni tanlang")


def period_keyboard(token):
    rows = [[InlineKeyboardButton(text=label, callback_data=f"pa:{token}:{days}") for days, label in PERIODS[i:i + 3]]
            for i in range(0, len(PERIODS), 3)]
    rows.append([InlineKeyboardButton(text="❌ Bekor qilish", callback_data=f"pa:{token}:x")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _label(name, username):
    label = html.escape(name or "Foydalanuvchi")
    return f"{label} (@{html.escape(username)})" if username else label


def _period_text(user, days):
    if not days:
        return "muddatsiz"
    until = timezone.localtime(user.premium_expires_at).strftime('%d.%m.%Y')
    return f"{days} kunga, {until} gacha"


async def _grant(bot, tg_id, days, create=False, username='', full_name=''):
    """Grant premium and tell the user. Returns the admin's report line, or None if the user is unknown."""
    user = await repo.set_premium(tg_id, days or None, create=create, username=username, full_name=full_name)
    if not user:
        return None
    period = _period_text(user, days)
    report = f"✅ {_label(full_name or user.full_name, username or user.username)} — Premium berildi ({period})."
    try:
        await bot.send_message(tg_id, f"👑 Sizga Premium berildi ({period}). Rahmat!")
    except (TelegramForbiddenError, TelegramBadRequest):
        report += "\nℹ️ U botni hali ishga tushirmagan: /start bosishi bilan Premium ishlaydi."
    return report


@router.message(Command('admin'))
async def admin_help(message: Message):
    await message.answer(ADMIN_HELP, reply_markup=admin_menu())


@router.message(F.users_shared)
async def on_user_picked(message: Message):
    shared = message.users_shared
    if not shared.users:
        return
    picked = shared.users[0]
    name = ' '.join(filter(None, [picked.first_name, picked.last_name]))
    label = _label(name, picked.username)
    if shared.request_id == PICK_TAKE:
        updated = await repo.revoke_premium(picked.user_id)
        await message.answer(f"✅ {label} — Premium olib tashlandi." if updated
                             else f"❌ {label} botdan foydalanmagan.")
        return
    if shared.request_id == PICK_GIVE:
        token = store.admin_picks.put({'id': picked.user_id, 'name': name, 'username': picked.username or ''})
        await message.answer(f"👤 {label}\nQancha muddatga Premium berasiz?", reply_markup=period_keyboard(token))


@router.callback_query(F.data.startswith('pa:'))
async def on_period(call: CallbackQuery, bot):
    _, token, days = call.data.split(':', 2)
    picked = store.admin_picks.get(token)
    if days == 'x' or picked is None:
        await call.answer()
        await call.message.edit_text("Bekor qilindi." if days == 'x' else "⌛ Eskirgan. Akkauntni qaytadan tanlang.")
        return
    await call.answer("Bajarildi")
    report = await _grant(bot, picked['id'], int(days), create=True,
                          username=picked['username'], full_name=picked['name'])
    await call.message.edit_text(report)


@router.message(F.text.in_({BTN_GIVE, BTN_TAKE}))
async def old_client(message: Message):
    # The button only sends its text on Telegram apps too old to open the account picker.
    await message.answer("Telegram ilovangiz akkaunt tanlash oynasini ochmadi: ilovani yangilang "
                         "yoki /premium_add @username 30 deb yozing.")


@router.message(F.text == BTN_CLOSE)
async def close_menu(message: Message):
    await message.answer("Admin menyusi yopildi. Qayta ochish: /admin", reply_markup=ReplyKeyboardRemove())


@router.message(Command('stats'))
async def stats(message: Message):
    s = await repo.stats()
    await message.answer(
        "📊 <b>Statistika</b>\n\n"
        f"👥 Foydalanuvchilar: <b>{s['users']}</b>\n"
        f"🆕 Bugun qo'shilgan: {s['new_today']}\n"
        f"🟢 So'nggi 24 soatda faol: {s['active_24h']}\n"
        f"🚫 Botni bloklagan: {s['blocked']}\n"
        f"👑 Premium: {s['premium']}\n\n"
        f"📥 Bugungi yuklashlar: {s['downloads_today']}\n"
        f"📦 Jami yuklashlar: {s['downloads_total']}\n"
        f"♻️ Keshdagi fayllar: {s['cached_files']}\n"
        f"🎚 Bepul kunlik limit: {s['free_limit']}"
    )


@router.message(Command('premium_add'))
async def premium_add(message: Message, command: CommandObject, bot):
    args = _args(command)
    if not args:
        await message.answer("Pastdagi «👑 Premium berish» tugmasini bosib akkauntni tanlang.", reply_markup=admin_menu())
        return
    tg_id = await _resolve(args[0])
    days = _parse_id(args[1]) if len(args) > 1 else None
    if len(args) > 1 and not days:
        await message.answer("Foydalanish: /premium_add @username [kun]")
        return
    report = await _grant(bot, tg_id, days) if tg_id is not None else None
    await message.answer(report or "❌ Bu foydalanuvchi botga hali yozmagan. Pastdagi tugma bilan akkauntni tanlang.",
                         reply_markup=None if report else admin_menu())


@router.message(Command('premium_del'))
async def premium_del(message: Message, command: CommandObject):
    args = _args(command)
    if not args:
        await message.answer("Pastdagi «➖ Premiumni olish» tugmasini bosib akkauntni tanlang.", reply_markup=admin_menu())
        return
    tg_id = await _resolve(args[0])
    updated = await repo.revoke_premium(tg_id) if tg_id is not None else 0
    await message.answer("✅ Premium olib tashlandi." if updated else "❌ Foydalanuvchi topilmadi.")


@router.message(Command('ban', 'unban'))
async def ban(message: Message, command: CommandObject):
    tg_id = await _resolve((_args(command) or [None])[0])
    if tg_id is None:
        await message.answer(f"Foydalanish: /{command.command} @username yoki id")
        return
    if tg_id in settings.BOT_ADMIN_IDS:
        await message.answer("❌ Adminni bloklab bo'lmaydi.")
        return
    updated = await repo.set_banned(tg_id, command.command == 'ban')
    await message.answer("✅ Bajarildi." if updated else "❌ Foydalanuvchi topilmadi.")


@router.message(Command('setlimit'))
async def setlimit(message: Message, command: CommandObject):
    value = _parse_id((_args(command) or [None])[0])
    if value is None or not 0 <= value <= 100000:
        await message.answer(f"Hozirgi limit: <b>{await repo.free_limit()}</b>\nFoydalanish: /setlimit &lt;son&gt;")
        return
    await message.answer(f"✅ Bepul foydalanuvchilar uchun kunlik limit: <b>{await repo.set_free_limit(value)}</b> "
                         "(sayt bilan umumiy).")


@router.message(Command('broadcast'))
async def broadcast(message: Message, bot):
    source = message.reply_to_message
    if not source:
        await message.answer("Yubormoqchi bo'lgan xabarga javob (reply) qilib /broadcast yozing.")
        return
    targets = await repo.broadcast_targets()
    status = await message.answer(f"📣 {len(targets)} ta foydalanuvchiga yuborilmoqda...")
    asyncio.create_task(_broadcast(bot, source.chat.id, source.message_id, targets, status))


async def _broadcast(bot, from_chat_id, message_id, targets, status):
    sent, blocked, failed = 0, [], 0
    for tg_id in targets:
        for _ in range(2):
            try:
                await bot.copy_message(tg_id, from_chat_id, message_id)
                sent += 1
            except TelegramRetryAfter as exc:
                await asyncio.sleep(exc.retry_after + 1)
                continue
            except TelegramForbiddenError:
                blocked.append(tg_id)
            except TelegramBadRequest:
                failed += 1
            except Exception:
                log.exception("Broadcast to %s failed", tg_id)
                failed += 1
            break
        await asyncio.sleep(0.05)  # stay under Telegram's ~30 messages/second
    await repo.mark_blocked(blocked)
    try:
        await status.edit_text(f"✅ Yuborildi: {sent}\n🚫 Bloklagan: {len(blocked)}\n⚠️ Xato: {failed}")
    except TelegramBadRequest:
        pass
