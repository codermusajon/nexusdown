"""Process-wide runtime values shared by the handlers."""

import asyncio
from contextlib import asynccontextmanager

from django.conf import settings

MB = 1024 * 1024
UPLOAD_TIMEOUT = 900  # seconds for one upload to Telegram

_jobs = asyncio.Semaphore(max(settings.BOT_MAX_JOBS, 1))
bot_username = ''


def upload_limit_bytes():
    return settings.BOT_UPLOAD_LIMIT_MB * MB


def link_limit_bytes():
    return settings.BOT_LINK_MAX_MB * MB


def file_download_limit_bytes():
    return settings.BOT_FILE_DOWNLOAD_LIMIT_MB * MB


@asynccontextmanager
async def heavy_job():
    """Caps concurrent downloads/conversions across all users."""
    async with _jobs:
        yield
