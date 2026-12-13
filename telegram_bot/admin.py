from django.contrib import admin

from .models import CachedTelegramFile, TelegramUser


@admin.register(TelegramUser)
class TelegramUserAdmin(admin.ModelAdmin):
    list_display = ('telegram_id', 'username', 'full_name', 'is_premium', 'premium_expires_at',
                    'downloads_count', 'shazam_count', 'is_blocked', 'is_banned', 'last_seen_at', 'created_at')
    list_filter = ('is_premium', 'is_blocked', 'is_banned', 'created_at')
    search_fields = ('telegram_id', 'username', 'full_name')
    actions = ['grant_premium', 'revoke_premium', 'ban', 'unban']

    @admin.action(description="Premium berish (muddatsiz)")
    def grant_premium(self, request, queryset):
        queryset.update(is_premium=True, premium_expires_at=None)

    @admin.action(description="Premiumni olib tashlash")
    def revoke_premium(self, request, queryset):
        queryset.update(is_premium=False)

    @admin.action(description="Bloklash (bot javob bermaydi)")
    def ban(self, request, queryset):
        queryset.update(is_banned=True)

    @admin.action(description="Blokdan chiqarish")
    def unban(self, request, queryset):
        queryset.update(is_banned=False)


@admin.register(CachedTelegramFile)
class CachedTelegramFileAdmin(admin.ModelAdmin):
    list_display = ('title', 'kind', 'created_at')
    list_filter = ('kind',)
    search_fields = ('title', 'key')
