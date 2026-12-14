from django.contrib import admin

from .models import AppDevice, AppLoginCode, CachedTelegramFile, TelegramUser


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


class ReadOnlyLoginAdmin(admin.ModelAdmin):
    list_select_related = ('telegram_user',)
    search_fields = ('telegram_user__telegram_id', 'telegram_user__username')
    ordering = ('-created_at',)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AppLoginCode)
class AppLoginCodeAdmin(ReadOnlyLoginAdmin):
    list_display = fields = ('telegram_user', 'created_at', 'expires_at', 'used_at', 'attempts')


@admin.register(AppDevice)
class AppDeviceAdmin(ReadOnlyLoginAdmin):
    list_display = fields = ('telegram_user', 'active', 'created_at', 'last_seen_at')
    list_filter = ('active',)
