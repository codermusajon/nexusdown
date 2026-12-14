import secrets
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, models, transaction
from django.utils.crypto import salted_hmac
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

def login_digest(purpose, value):
    # Low-entropy codes must not be recoverable from a database backup alone.
    return salted_hmac('nexusdown.app.' + purpose, value, algorithm='sha256').hexdigest()


class AppLoginCode(models.Model):
    telegram_user = models.ForeignKey(TelegramUser, on_delete=models.CASCADE, related_name='login_codes')
    code_digest = models.CharField(max_length=64, db_index=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(db_index=True)
    used_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['telegram_user'], condition=models.Q(used_at=None),
                                    name='app_one_unused_code_per_user'),
            models.UniqueConstraint(fields=['code_digest'], condition=models.Q(used_at=None),
                                    name='app_unique_unused_code'),
        ]

    @property
    def is_valid(self):
        return self.used_at is None and self.attempts < 5 and timezone.now() < self.expires_at

    @classmethod
    @transaction.atomic
    def issue(cls, user, ttl_minutes=10):
        now = timezone.now()
        # Acquire the write lock before reading on SQLite. Recheck bans here, too.
        if not TelegramUser.objects.filter(pk=user.pk, is_banned=False).update(last_seen_at=now):
            raise PermissionError('banned')
        cls.objects.filter(telegram_user=user, used_at=None).update(used_at=now)
        cls.objects.filter(expires_at__lt=now - timedelta(days=1)).delete()
        for _ in range(20):
            raw = f'{secrets.randbelow(1_000_000):06d}'
            digest = login_digest('code', raw)
            if cls.objects.filter(code_digest=digest).exists():
                continue
            try:
                with transaction.atomic():
                    entry = cls.objects.create(telegram_user=user, code_digest=digest,
                                               expires_at=now + timedelta(minutes=ttl_minutes))
            except IntegrityError:
                continue
            entry.code = raw  # available to the issuing bot only
            return entry
        raise RuntimeError('Could not allocate a unique login code')


class AppDevice(models.Model):
    telegram_user = models.ForeignKey(TelegramUser, on_delete=models.CASCADE, related_name='devices')
    device_id = models.CharField(max_length=128)
    token_digest = models.CharField(max_length=64, unique=True, editable=False)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_seen_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['telegram_user'], condition=models.Q(active=True),
                                    name='app_one_active_device_per_user'),
        ]

    @classmethod
    @transaction.atomic
    def bind(cls, user, device_id):
        cls.objects.filter(telegram_user=user, active=True).update(active=False)
        token = secrets.token_hex(32)
        device = cls.objects.create(telegram_user=user, device_id=device_id,
                                    token_digest=login_digest('token', token))
        device.token = token
        return device


class AppLoginThrottle(models.Model):
    """Short-lived failed attempts shared by all Passenger workers."""
    key = models.CharField(max_length=64, primary_key=True)
    attempts = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField(db_index=True)
