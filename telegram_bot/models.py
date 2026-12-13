from django.conf import settings
from django.db import models
from django.utils import timezone


class TelegramUser(models.Model):
    """Everyone who has written to the bot. The daily quota lives in DailySearchTracker
    (identifier 'tg_<telegram_id>') and downloads in DownloadRecord (guest_id 'tg_<telegram_id>'),
    so the website's admin dashboard keeps showing bot activity too."""

    telegram_id = models.BigIntegerField(unique=True)
    username = models.CharField(max_length=64, blank=True, default='')
    full_name = models.CharField(max_length=200, blank=True, default='')
    language_code = models.CharField(max_length=16, blank=True, default='')
    is_premium = models.BooleanField(default=False)
    premium_expires_at = models.DateTimeField(null=True, blank=True)
    # The user blocked the bot (a broadcast bounced); cleared as soon as they write again.
    is_blocked = models.BooleanField(default=False)
    # Set by an admin: every update from this user is ignored.
    is_banned = models.BooleanField(default=False)
    downloads_count = models.PositiveIntegerField(default=0)
    shazam_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-created_at']

    @property
    def is_admin(self):
        return self.telegram_id in settings.BOT_ADMIN_IDS

    @property
    def is_premium_active(self):
        if self.is_admin:  # admins always get premium limits; they can't pick themselves in the account picker
            return True
        if not self.is_premium:
            return False
        if self.premium_expires_at and timezone.now() > self.premium_expires_at:
            return False
        return True

    @property
    def quota_identifier(self):
        return f"tg_{self.telegram_id}"

    def __str__(self):
        name = f"@{self.username}" if self.username else (self.full_name or str(self.telegram_id))
        return f"{name} ({'PREMIUM' if self.is_premium_active else 'FREE'})"


class CachedTelegramFile(models.Model):
    """A file already uploaded to Telegram, keyed by source URL + variant, so the same
    video/song is re-sent by file_id instead of being downloaded and uploaded again."""

    key = models.CharField(max_length=64, unique=True)
    file_id = models.CharField(max_length=255)
    kind = models.CharField(max_length=20)  # video / audio / photo / document
    title = models.CharField(max_length=300, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.kind}: {self.title or self.key}"
