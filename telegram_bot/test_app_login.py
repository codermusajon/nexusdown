import json
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from django.test import TestCase, override_settings
from django.utils import timezone

from .bot.handlers.account import send_code
from .models import AppDevice, AppLoginCode, AppLoginThrottle, TelegramUser


@override_settings(BOT_ADMIN_IDS={888888888})
class AppLoginTests(TestCase):
    def setUp(self):
        self.user = TelegramUser.objects.create(telegram_id=313131, username='sinov')

    def post(self, endpoint, **fields):
        return self.client.post('/api/app/' + endpoint, json.dumps(fields), content_type='application/json')

    def login(self, device='first'):
        code = AppLoginCode.issue(self.user).code
        response = self.post('redeem', code=code, device_id=device, app_version='1.6')
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_leading_zero_rotation_and_replay(self):
        with patch('telegram_bot.models.secrets.randbelow', side_effect=[10, 10, 20]):
            first = AppLoginCode.issue(self.user)
            second = AppLoginCode.issue(self.user)
        self.assertEqual(second.code, '000020')
        self.assertEqual(self.post('redeem', code=first.code, device_id='a').json()['error'], 'invalid_code')
        result = self.post('redeem', code=second.code, device_id='a').json()
        self.assertEqual(result['name'], '@sinov')
        self.assertRegex(result['token'], '^[a-f0-9]{64}$')
        self.assertNotEqual(AppDevice.objects.get().token_digest, result['token'])
        self.assertNotEqual(second.code_digest, second.code)
        self.assertEqual(self.post('redeem', code=second.code, device_id='b').status_code, 400)

    def test_device_change_and_logout(self):
        old = self.login()
        new = self.login('second')
        self.assertEqual(AppDevice.objects.filter(active=True).count(), 1)
        self.assertEqual(self.post('status', token=old['token']).status_code, 401)
        self.assertTrue(self.post('status', token=new['token']).json()['valid'])
        for _ in range(2):
            self.assertEqual(self.post('logout', token=new['token']).json(), {'ok': True})
        self.assertEqual(self.post('status', token=new['token']).json(), {'valid': False})

    def test_premium_sync_expiry_and_revoke(self):
        initial = self.login()
        self.assertFalse(initial['premium'])
        def status():
            return self.post('status', token=initial['token']).json()
        self.user.is_premium = True
        self.user.premium_expires_at = timezone.now() + timedelta(days=2)
        self.user.save()
        self.assertTrue(status()['premium'])
        self.assertTrue(status()['premium_expires_at'].endswith('Z'))
        self.user.premium_expires_at = timezone.now() - timedelta(seconds=1)
        self.user.save()
        self.assertFalse(status()['premium'])
        self.user.premium_expires_at = None
        self.user.save()
        self.assertTrue(status()['premium'])
        self.user.is_premium = False
        self.user.save()
        self.assertFalse(status()['premium'])

    def test_admin(self):
        self.user.telegram_id = 888888888
        self.user.premium_expires_at = timezone.now() - timedelta(days=1)
        self.user.save()
        data = self.login()
        self.assertTrue(data['premium'])
        self.assertIsNone(data['premium_expires_at'])

    def test_banned(self):
        session = self.login()
        issued = AppLoginCode.issue(self.user)
        self.user.is_banned = True
        self.user.save()
        with self.assertRaises(PermissionError):
            AppLoginCode.issue(self.user)
        self.assertEqual(self.post('redeem', code=issued.code, device_id='x').json()['error'], 'banned')
        self.assertEqual(self.post('status', token=session['token']).status_code, 401)

    def test_expired(self):
        code = AppLoginCode.issue(self.user, ttl_minutes=-1).code
        self.assertEqual(self.post('redeem', code=code, device_id='test').json()['error'], 'expired_code')

    def test_throttle_even_when_wrong_number_has_no_matching_user(self):
        for i in range(5):
            response = self.post('redeem', code='000000', device_id='device')
            self.assertEqual(response.json()['error'], 'invalid_code' if i < 4 else 'too_many_attempts')
        code = AppLoginCode.issue(self.user).code
        self.assertEqual(self.post('redeem', code=code, device_id='device').json()['error'], 'too_many_attempts')
        AppLoginThrottle.objects.update(expires_at=timezone.now())
        self.assertTrue(self.post('redeem', code=code, device_id='device').json()['ok'])

    def test_other_user_code_collision(self):
        other = TelegramUser.objects.create(telegram_id=123)
        with patch('telegram_bot.models.secrets.randbelow', side_effect=[1, 1, 2]):
            one = AppLoginCode.issue(self.user)
            two = AppLoginCode.issue(other)
        self.assertNotEqual(one.code, two.code)
        self.assertEqual(self.post('redeem', code=one.code, device_id='dev').json()['telegram_id'], 313131)

    def test_errors_are_json(self):
        for api in ['status', 'redeem', 'logout']:
            url = '/api/app/' + api
            self.assertEqual(self.client.get(url).status_code, 405)
            for text in ['{', '[]', '""', 'null']:
                self.assertEqual(self.client.post(url, text, content_type='application/json').json()['error'],
                                 'invalid_json')
        self.assertEqual(self.post('status', token=[]).status_code, 401)
        self.assertEqual(self.post('redeem', code=42, device_id='device').status_code, 400)
        self.assertEqual(self.post('redeem', code='000000', device_id='').status_code, 400)

    async def test_private_bot_refresh(self):
        msg = SimpleNamespace(chat=SimpleNamespace(id=self.user.telegram_id), answer=AsyncMock(),
                              edit_text=AsyncMock())
        await send_code(msg, self.user)
        msg.answer.assert_awaited_once()
        self.assertTrue(msg.answer.await_args.kwargs['protect_content'])
        self.assertEqual(msg.answer.await_args.kwargs['reply_markup'].inline_keyboard[0][0].callback_data,
                         'app:refresh')
        await send_code(msg, self.user, refresh=True)
        msg.edit_text.assert_awaited_once()
        self.assertNotEqual(msg.answer.await_args.args[0], msg.edit_text.await_args.args[0])
        self.assertEqual(await AppLoginCode.objects.filter(used_at=None).acount(), 1)
        msg.chat.id = -1234
        await send_code(msg, self.user)
        msg.answer.assert_awaited_once()
