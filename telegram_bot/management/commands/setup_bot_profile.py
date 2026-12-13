import asyncio
import os

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = ("Set the bot's description and short description from telegram_bot/bot/texts.py, "
            "and optionally its profile photo (--photo path/to/image).")

    def add_arguments(self, parser):
        parser.add_argument('--photo', help='Image for the bot avatar (JPG/PNG/WEBP, square works best).')

    def handle(self, *args, **options):
        if not settings.BOT_TOKEN:
            raise CommandError("BOT_TOKEN is not set.")
        photo = options.get('photo')
        if photo and not os.path.isfile(photo):
            raise CommandError(f"File not found: {photo}")
        for line in asyncio.run(self._apply(photo)):
            self.stdout.write(self.style.SUCCESS(line))

    async def _apply(self, photo):
        from aiogram.types import BufferedInputFile, InputProfilePhotoStatic

        from telegram_bot.bot import texts
        from telegram_bot.bot.app import build_bot

        done = []
        bot = build_bot()
        try:
            await bot.set_my_description(description=texts.BOT_DESCRIPTION)
            done.append(f"Description set ({len(texts.BOT_DESCRIPTION)}/512)")
            await bot.set_my_short_description(short_description=texts.BOT_SHORT_DESCRIPTION)
            done.append(f"Short description set ({len(texts.BOT_SHORT_DESCRIPTION)}/120)")
            if photo:
                jpeg = await asyncio.to_thread(_to_square_jpeg, photo)
                await bot.set_my_profile_photo(
                    photo=InputProfilePhotoStatic(photo=BufferedInputFile(jpeg, filename='avatar.jpg')))
                done.append("Profile photo set")
        finally:
            await bot.session.close()
        return done


def _to_square_jpeg(path, size=640):
    """Telegram wants a JPEG; center-crop to a square so the circle crop looks right."""
    import io

    from PIL import Image

    with Image.open(path) as img:
        img = img.convert('RGB')
        side = min(img.size)
        left, top = (img.width - side) // 2, (img.height - side) // 2
        img = img.crop((left, top, left + side, top + side)).resize((size, size), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, 'JPEG', quality=92)
        return buf.getvalue()
