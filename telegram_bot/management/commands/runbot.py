import asyncio
import logging
import sys

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Run the NexusDown Telegram bot (long polling). Needs BOT_TOKEN in the environment or .env."

    def handle(self, *args, **options):
        if not settings.BOT_TOKEN:
            raise CommandError("BOT_TOKEN is not set. Create a bot with @BotFather and add BOT_TOKEN=... to .env")
        logging.basicConfig(
            level=logging.INFO, stream=sys.stdout,
            format='%(asctime)s %(levelname)s %(name)s: %(message)s')
        logging.getLogger('aiogram.event').setLevel(logging.WARNING)

        from telegram_bot.bot.app import run_polling
        try:
            asyncio.run(run_polling())
        except KeyboardInterrupt:
            pass
