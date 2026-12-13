"""Database access for the bot. Django's ORM is synchronous, so every function here is
wrapped with sync_to_async and must be awaited from handlers."""

import hashlib
from datetime import timedelta

from asgiref.sync import sync_to_async
from django.db.models import F, Q
from django.utils import timezone

from downloader.models import DailySearchTracker, DownloadRecord, SiteSettings
from telegram_bot.models import CachedTelegramFile, TelegramUser

LAST_SEEN_RESOLUTION = timedelta(minutes=5)


def _guest_id(telegram_id):
    return f"tg_{telegram_id}"


def _sync_touch_user(tg_user):
    """Create or refresh the TelegramUser for an aiogram User (writes at most every few minutes)."""
    full_name = (tg_user.full_name or '')[:200]
    username = (tg_user.username or '')[:64]
    language = (tg_user.language_code or '')[:16]
    user, created = TelegramUser.objects.get_or_create(
        telegram_id=tg_user.id,
        defaults={'username': username, 'full_name': full_name, 'language_code': language},
    )
    if created:
        return user
    now = timezone.now()
    changed = (user.username != username or user.full_name != full_name or user.is_blocked
               or now - user.last_seen_at > LAST_SEEN_RESOLUTION)
    if changed:
        user.username, user.full_name, user.language_code = username, full_name, language
        user.is_blocked = False
        user.last_seen_at = now
        user.save(update_fields=['username', 'full_name', 'language_code', 'is_blocked', 'last_seen_at'])
    return user


touch_user = sync_to_async(_sync_touch_user)


def _sync_quota(user):
    """{'limit': int|None, 'used': int} for today; limit None means unlimited (premium)."""
    limit = None if user.is_premium_active else SiteSettings.load().free_daily_limit
    tracker = DailySearchTracker.objects.filter(identifier=user.quota_identifier, date=timezone.localdate()).first()
    return {'limit': limit, 'used': tracker.search_count if tracker else 0}


quota = sync_to_async(_sync_quota)


def quota_exceeded(q):
    return q['limit'] is not None and q['used'] >= q['limit']


@sync_to_async
def consume_quota(user):
    tracker, _ = DailySearchTracker.objects.get_or_create(identifier=user.quota_identifier, date=timezone.localdate())
    DailySearchTracker.objects.filter(pk=tracker.pk).update(search_count=F('search_count') + 1)


@sync_to_async
def log_download(user, title, url, media_type, format_label, file_size=0, duration=None):
    DownloadRecord.objects.create(
        title=(title or 'Telegram yuklash')[:500],
        original_url=url or '',
        media_type=media_type,
        format_label=(format_label or '')[:50],
        file_size=file_size or 0,
        duration_seconds=int(duration) if duration else None,
        status='completed',
        guest_id=_guest_id(user.telegram_id),
    )
    TelegramUser.objects.filter(pk=user.pk).update(downloads_count=F('downloads_count') + 1)


@sync_to_async
def count_shazam(user):
    TelegramUser.objects.filter(pk=user.pk).update(shazam_count=F('shazam_count') + 1)


@sync_to_async
def history(user, limit=10):
    return list(DownloadRecord.objects.filter(guest_id=_guest_id(user.telegram_id))[:limit])


def cache_key(*parts):
    return hashlib.sha256('|'.join(str(p) for p in parts).encode('utf-8')).hexdigest()


@sync_to_async
def cached_file(key):
    return CachedTelegramFile.objects.filter(key=key).first()


@sync_to_async
def remember_file(key, file_id, kind, title=''):
    CachedTelegramFile.objects.update_or_create(
        key=key, defaults={'file_id': file_id, 'kind': kind, 'title': (title or '')[:300]})


@sync_to_async
def forget_file(key):
    CachedTelegramFile.objects.filter(key=key).delete()


# --- admin ---------------------------------------------------------------------------

@sync_to_async
def stats():
    today = timezone.localdate()
    since = timezone.now() - timedelta(days=1)
    users = TelegramUser.objects
    bot_records = DownloadRecord.objects.filter(guest_id__startswith='tg_')
    now = timezone.now()
    return {
        'users': users.count(),
        'new_today': users.filter(created_at__date=today).count(),
        'active_24h': users.filter(last_seen_at__gte=since).count(),
        'blocked': users.filter(is_blocked=True).count(),
        'premium': users.filter(is_premium=True).filter(
            Q(premium_expires_at__isnull=True) | Q(premium_expires_at__gt=now)).count(),
        'downloads_today': bot_records.filter(created_at__date=today).count(),
        'downloads_total': bot_records.count(),
        'cached_files': CachedTelegramFile.objects.count(),
        'free_limit': SiteSettings.load().free_daily_limit,
    }


@sync_to_async
def find_user(telegram_id):
    return TelegramUser.objects.filter(telegram_id=telegram_id).first()


@sync_to_async
def find_user_by_username(username):
    return TelegramUser.objects.filter(username__iexact=username.lstrip('@')).first()


@sync_to_async
def set_premium(telegram_id, days=None, create=False, username='', full_name=''):
    """Grant premium: forever when days is None, otherwise `days` more (added to a premium that is
    still running). Returns the user, or None if unknown and not `create`. With `create` (an account
    picked in Telegram) someone who hasn't opened the bot yet gets a record now, ready for their /start."""
    if create:
        user, _ = TelegramUser.objects.get_or_create(
            telegram_id=telegram_id, defaults={'username': (username or '')[:64], 'full_name': (full_name or '')[:200]})
    else:
        user = TelegramUser.objects.filter(telegram_id=telegram_id).first()
        if not user:
            return None
    now = timezone.now()
    if days:
        running = user.is_premium_active and user.premium_expires_at and user.premium_expires_at > now
        user.premium_expires_at = (user.premium_expires_at if running else now) + timedelta(days=days)
    else:
        user.premium_expires_at = None
    user.is_premium = True
    user.save(update_fields=['is_premium', 'premium_expires_at'])
    return user


@sync_to_async
def revoke_premium(telegram_id):
    return TelegramUser.objects.filter(telegram_id=telegram_id).update(is_premium=False, premium_expires_at=None)


@sync_to_async
def set_banned(telegram_id, banned):
    return TelegramUser.objects.filter(telegram_id=telegram_id).update(is_banned=banned)


@sync_to_async
def set_free_limit(value):
    site = SiteSettings.load()
    site.free_daily_limit = value
    site.save(update_fields=['free_daily_limit', 'updated_at'])
    return site.free_daily_limit


@sync_to_async
def free_limit():
    return SiteSettings.load().free_daily_limit


@sync_to_async
def broadcast_targets():
    return list(TelegramUser.objects.filter(is_blocked=False, is_banned=False).values_list('telegram_id', flat=True))


@sync_to_async
def mark_blocked(telegram_ids):
    if telegram_ids:
        TelegramUser.objects.filter(telegram_id__in=telegram_ids).update(is_blocked=True)
