"""JSON API for the Android client. Credentials never travel in a query string."""
import json
import logging
import re
from datetime import timedelta, timezone as dt_timezone
from functools import wraps

from django.core.exceptions import RequestDataTooBig
from django.http import JsonResponse
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.cache import never_cache

from .models import AppDevice, AppLoginCode, AppLoginThrottle, login_digest

log = logging.getLogger(__name__)


def error(reason, status=400):
    return JsonResponse({'ok': False, 'error': reason}, status=status)


def api(view):
    @csrf_exempt
    @never_cache
    @wraps(view)
    def handle(request):
        if request.method != 'POST':
            response = error('method_not_allowed', 405)
            response['Allow'] = 'POST'
            return response
        if request.content_type != 'application/json':
            return error('invalid_json')
        try:
            if int(request.META.get('CONTENT_LENGTH') or 0) > 4096 or len(request.body) > 4096:
                return error('invalid_json')
            payload = json.loads(request.body)
            if not isinstance(payload, dict):
                return error('invalid_json')
        except (ValueError, UnicodeError, RequestDataTooBig, RecursionError):
            return error('invalid_json')
        try:
            return view(request, payload)
        except Exception:
            log.exception('App API failed in %s', view.__name__)
            return error('server_error', 503)
    return handle


def account(user):
    end = None if user.is_admin else user.premium_expires_at
    return {
        'name': f'@{user.username}' if user.username else user.full_name or str(user.telegram_id),
        'premium': user.is_premium_active,
        'premium_expires_at': end.astimezone(dt_timezone.utc).isoformat().replace('+00:00', 'Z') if end else None,
    }


@api
@transaction.atomic
def redeem(request, payload):
    raw = payload.get('code')
    device_id = payload.get('device_id')
    if not isinstance(device_id, str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}', device_id):
        return error('invalid_device')
    if not isinstance(raw, str) or not re.fullmatch(r'[0-9]{6}', raw):
        return error('invalid_code')
    now = timezone.now()
    # A wrong number does not identify an account. Count misses per installation
    # and IP, without letting one person invalidate an unrelated user's code.
    AppLoginThrottle.objects.filter(expires_at__lte=now).delete()
    address = request.META.get('REMOTE_ADDR', 'unknown')
    if address in ('127.0.0.1', '::1'):
        # The local fhost proxy appends its peer after any incoming values.
        address = request.META.get('HTTP_X_FORWARDED_FOR', '').split(',')[-1].strip() or address
    limits = [
        (login_digest('ip', address), 30, 60),
        (login_digest('device', device_id), 5, 600),
    ]
    rows = []
    for key, limit, seconds in limits:
        row, _ = AppLoginThrottle.objects.select_for_update().get_or_create(
            key=key, defaults={'expires_at': now + timedelta(seconds=seconds)})
        if row.attempts >= limit:
            return error('too_many_attempts')
        rows.append(row)
    code = AppLoginCode.objects.select_for_update().select_related('telegram_user').filter(
        code_digest=login_digest('code', raw)).order_by('-pk').first()
    if not code or not code.is_valid:
        AppLoginThrottle.objects.filter(pk__in=[r.pk for r in rows]).update(attempts=F('attempts') + 1)
        if code and code.attempts < 5:
            code.attempts += 1
            if code.attempts == 5:
                code.used_at = now
            code.save(update_fields=['attempts', 'used_at'])
        if rows[1].attempts >= 4 or (code and code.attempts >= 5):
            return error('too_many_attempts')
        return error('expired_code' if code and code.expires_at <= now else 'invalid_code')
    if not AppLoginCode.objects.filter(pk=code.pk, used_at=None, expires_at__gt=timezone.now(),
                                       attempts__lt=5).update(used_at=now):
        return error('invalid_code')
    user = code.telegram_user
    if user.is_banned:
        return error('banned')
    device = AppDevice.bind(user, device_id)
    rows[1].delete()
    return JsonResponse({'ok': True, 'token': device.token, 'telegram_id': user.telegram_id, **account(user)})


def active_device(payload):
    token = payload.get('token')
    if not isinstance(token, str) or not re.fullmatch(r'[0-9a-f]{64}', token):
        return AppDevice.objects.none()
    return AppDevice.objects.filter(token_digest=login_digest('token', token), active=True)


@api
def status(request, payload):
    devices = active_device(payload)
    device = devices.select_related('telegram_user').first()
    if device and device.telegram_user.is_banned:
        devices.update(active=False)
    elif device and devices.update(last_seen_at=timezone.now()):
        return JsonResponse({'valid': True, **account(device.telegram_user)})
    return JsonResponse({'valid': False}, status=401)


@api
def logout(request, payload):
    active_device(payload).update(active=False)
    return JsonResponse({'ok': True})
