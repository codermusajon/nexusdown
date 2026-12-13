import asyncio
import io
import os
import shutil
import tempfile
import time
from datetime import timedelta
from unittest.mock import AsyncMock, patch

from aiogram.client.session.base import BaseSession
from asgiref.sync import sync_to_async
from aiogram.types import Message, Update
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image

from downloader.models import DailySearchTracker, DownloadRecord, SiteSettings
from telegram_bot.bot import delivery, media, repo, runtime, share, store
from telegram_bot.bot.handlers import pdf as pdf_handlers
from telegram_bot.bot.shazam import clip_offsets, parse_track
from telegram_bot.bot.store import RateLimiter, TTLStore
from telegram_bot.models import CachedTelegramFile, TelegramUser

ADMIN_ID = 777
USER_ID = 1001


# --- pure helpers ----------------------------------------------------------------------

class UrlHelperTests(TestCase):
    def test_extract_url_strips_trailing_punctuation(self):
        self.assertEqual(media.extract_url("ko'ring: https://www.instagram.com/reel/abc/)."),
                         'https://www.instagram.com/reel/abc/')
        self.assertIsNone(media.extract_url('Shahzoda Ayt'))

    def test_normalize_youtube_drops_playlist(self):
        self.assertEqual(media.normalize_url('https://www.youtube.com/watch?v=7wtfhZwyrcc&list=PL123&index=4'),
                         'https://www.youtube.com/watch?v=7wtfhZwyrcc')
        self.assertEqual(media.normalize_url('https://youtu.be/7wtfhZwyrcc?si=x'),
                         'https://www.youtube.com/watch?v=7wtfhZwyrcc')
        self.assertEqual(media.normalize_url('https://www.youtube.com/shorts/abc'), 'https://www.youtube.com/shorts/abc')


class OptionTests(TestCase):
    LIMIT = 50 * 1024 * 1024

    def test_locks_above_1080_for_free_users_and_flags_big_files(self):
        result = {'video_formats': [
            {'format_id': '401', 'height': 2160, 'ext': 'mp4', 'filesize': 300 * 1024 * 1024, 'label': '4K'},
            {'format_id': '137', 'height': 1080, 'ext': 'mp4', 'filesize': 80 * 1024 * 1024, 'label': '1080p'},
            {'format_id': '18', 'height': 360, 'ext': 'mp4', 'filesize': 10 * 1024 * 1024, 'label': '360p', 'has_audio': True},
        ]}
        free = media.build_options(result, False, self.LIMIT)
        self.assertEqual([o['locked'] for o in free], [True, False, False])
        self.assertEqual([o['too_big'] for o in free], [True, True, False])
        self.assertFalse(any(o['direct'] for o in free))
        premium = media.build_options(result, True, self.LIMIT)
        self.assertFalse(premium[0]['locked'])

    def test_carousel_prefers_video_per_item(self):
        result = {'video_formats': [
            {'format_id': 'v1', 'height': 720, 'ext': 'mp4', 'label': 'Video #1 (720p)', 'download_url': 'https://x/v1'},
            {'format_id': 'photo_1', 'height': 1080, 'ext': 'jpg', 'label': 'Photo #1 (HQ)', 'download_url': 'https://x/p1'},
            {'format_id': 'photo_2', 'height': 1080, 'ext': 'jpg', 'label': 'Photo #2 (HQ)', 'download_url': 'https://x/p2'},
        ]}
        items = media.carousel_items(media.build_options(result, False, self.LIMIT))
        self.assertEqual([(o['item'], o['kind']) for o in items], [(1, 'video'), (2, 'photo')])

    def test_tiktok_fallback_is_direct(self):
        result = {'video_formats': [{'format_id': 'tiktok_hd', 'height': 1080, 'ext': 'mp4', 'label': 'HD', 'download_url': 'https://x/v'}]}
        self.assertTrue(media.build_options(result, False, self.LIMIT)[0]['direct'])
        self.assertTrue(media.uses_direct_audio(result))


class ShazamParsingTests(TestCase):
    ANSWER = {
        'matches': [{'id': '1', 'offset': 10.0, 'timeskew': 0.0, 'frequencyskew': 0.0}],
        'track': {
            'title': 'Believer', 'subtitle': 'Imagine Dragons', 'url': 'https://www.shazam.com/track/340797987/believer',
            'isrc': 'USUM71700626', 'genres': {'primary': 'Alternative'},
            'images': {'coverart': 'https://img/400.jpg', 'coverarthq': 'https://img/hq.jpg'},
            'sections': [{'type': 'SONG', 'metadata': [
                {'title': 'Album', 'text': 'Evolve'}, {'title': 'Released', 'text': '2017'}]}],
            'hub': {'options': [{'actions': [{'uri': 'https://music.apple.com/uz/album/believer/1?i=2'}]}]},
        },
    }

    def test_parse_track(self):
        track = parse_track(self.ANSWER)
        self.assertEqual((track['title'], track['artist'], track['album'], track['year']),
                         ('Believer', 'Imagine Dragons', 'Evolve', '2017'))
        self.assertEqual(track['cover'], 'https://img/hq.jpg')
        self.assertTrue(track['apple_url'].startswith('https://music.apple.com'))

    def test_no_match(self):
        self.assertIsNone(parse_track({'matches': [], 'tagid': 'x'}))
        self.assertIsNone(parse_track({}))

    def test_clip_offsets(self):
        self.assertEqual(clip_offsets(8), [0.0])
        self.assertEqual(len(clip_offsets(30)), 2)
        long = clip_offsets(200)
        self.assertEqual(len(long), 3)
        self.assertTrue(all(0 <= o <= 200 - 12 for o in long))

    def test_split_song_title(self):
        self.assertEqual(delivery.split_song_title('Imagine Dragons - Believer (Official Music Video)'),
                         ('Imagine Dragons', 'Believer'))
        self.assertEqual(delivery.split_song_title('Ayt [Lyric Video]', 'Shahzoda - Topic'), ('Shahzoda', 'Ayt'))


class StoreTests(TestCase):
    def test_ttl_store_expires(self):
        s = TTLStore(ttl_seconds=60)
        token = s.put({'a': 1})
        self.assertEqual(s.get(token), {'a': 1})
        with patch('telegram_bot.bot.store.time.monotonic', return_value=time.monotonic() + 61):
            self.assertIsNone(s.get(token))
        self.assertLessEqual(len(token), 10)

    def test_rate_limiter(self):
        limiter = RateLimiter()
        self.assertFalse(limiter.hit('k', 2))
        self.assertFalse(limiter.hit('k', 2))
        self.assertTrue(limiter.hit('k', 2))


# --- database helpers ------------------------------------------------------------------

class RepoTests(TestCase):
    def setUp(self):
        self.user = TelegramUser.objects.create(telegram_id=USER_ID, username='ali')
        site = SiteSettings.load()
        site.free_daily_limit = 2
        site.save()

    async def test_quota_free_premium_and_expired_premium(self):
        q = await repo.quota(self.user)
        self.assertEqual(q, {'limit': 2, 'used': 0})
        await repo.consume_quota(self.user)
        await repo.consume_quota(self.user)
        self.assertTrue(repo.quota_exceeded(await repo.quota(self.user)))

        self.user.is_premium = True
        self.assertIsNone((await repo.quota(self.user))['limit'])
        self.user.premium_expires_at = timezone.now() - timedelta(days=1)
        self.assertEqual((await repo.quota(self.user))['limit'], 2)

    async def test_log_download_counts_and_shows_in_history(self):
        await repo.log_download(self.user, 'Song', 'https://youtu.be/x', 'audio', 'MP3', 1234)
        records = await repo.history(self.user)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].guest_id, f'tg_{USER_ID}')
        await self.user.arefresh_from_db()
        self.assertEqual(self.user.downloads_count, 1)


# --- full handler flows through a fake Telegram API --------------------------------------

class FakeSession(BaseSession):
    """Records every Bot API call and answers with plausible objects."""

    def __init__(self):
        super().__init__()
        self.calls = []
        self._next_id = 5000

    async def close(self):
        pass

    async def stream_content(self, *args, **kwargs):
        yield b''

    def _message(self, bot, method, **content):
        self._next_id += 1
        data = {'message_id': getattr(method, 'message_id', None) or self._next_id, 'date': int(time.time()),
                'chat': {'id': getattr(method, 'chat_id', None) or USER_ID, 'type': 'private'}, **content}
        return Message.model_validate(data, context={'bot': bot})

    async def make_request(self, bot, method, timeout=None):
        self.calls.append(method)
        name = type(method).__name__
        n = len(self.calls)
        if name == 'GetMe':
            from aiogram.types import User
            return User(id=42, is_bot=True, first_name='Bot', username='nexus_test_bot')
        if name == 'SendVideo':
            return self._message(bot, method, video={'file_id': f'vid{n}', 'file_unique_id': f'u{n}', 'width': 1, 'height': 1, 'duration': 1})
        if name == 'SendAudio':
            return self._message(bot, method, audio={'file_id': f'aud{n}', 'file_unique_id': f'u{n}', 'duration': 1})
        if name == 'SendPhoto':
            return self._message(bot, method, photo=[{'file_id': f'pho{n}', 'file_unique_id': f'u{n}', 'width': 1, 'height': 1}])
        if name == 'SendDocument':
            return self._message(bot, method, document={'file_id': f'doc{n}', 'file_unique_id': f'u{n}'})
        if name in ('SendMessage', 'EditMessageText'):
            return self._message(bot, method, text=method.text)
        if name == 'SendMediaGroup':
            return [self._message(bot, method, text='m') for _ in method.media]
        return True

    def named(self, name):
        return [c for c in self.calls if type(c).__name__ == name]

    def texts(self):
        return [c.text for c in self.calls if type(c).__name__ in ('SendMessage', 'EditMessageText')]


def _jpeg_bytes(color):
    buf = io.BytesIO()
    Image.new('RGB', (40, 60), color).save(buf, 'JPEG')
    return buf.getvalue()


YOUTUBE_RESULT = {
    'status': 'success', 'title': 'Imagine Dragons - Believer', 'uploader': 'ImagineDragons', 'duration': 217,
    'thumbnail': 'https://i.ytimg.com/vi/7wtfhZwyrcc/hqdefault.jpg', 'audio_url': 'https://rr.googlevideo.com/a',
    'video_formats': [
        {'format_id': '401', 'height': 2160, 'ext': 'mp4', 'filesize': 0, 'label': '4K', 'download_url': 'https://g/401'},
        {'format_id': '137', 'height': 1080, 'ext': 'mp4', 'filesize': 20 * 1024 * 1024, 'label': '1080p', 'download_url': 'https://g/137'},
        {'format_id': '18', 'height': 360, 'ext': 'mp4', 'filesize': 5 * 1024 * 1024, 'label': '360p', 'download_url': 'https://g/18', 'has_audio': True},
    ],
}
TIKTOK_RESULT = {
    'status': 'success', 'title': 'Funny cat', 'uploader': 'cat', 'thumbnail': 'https://p/cover.jpg',
    'audio_url': 'https://p/music.mp3',
    'video_formats': [{'format_id': 'tiktok_hd', 'height': 1080, 'ext': 'mp4', 'filesize_mb': 3.1, 'label': 'HD', 'download_url': 'https://p/v.mp4'}],
}
TRACK = {'title': 'Believer', 'artist': 'Imagine Dragons', 'album': 'Evolve', 'year': '2017', 'genre': 'Alternative',
         'cover': 'https://img/hq.jpg', 'shazam_url': 'https://www.shazam.com/track/1', 'apple_url': None, 'isrc': 'USUM71700626'}


def _fake_file(workdir, name, data=b'\x00' * 2048):
    path = os.path.join(workdir, name)
    with open(path, 'wb') as fh:
        fh.write(data)
    return path


@override_settings(BOT_ADMIN_IDS={ADMIN_ID})
class BotFlowTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from telegram_bot.bot.app import build_dispatcher
        cls.dp = build_dispatcher()  # routers are module-level, so one dispatcher per process

    def setUp(self):
        from telegram_bot.bot.app import build_bot
        self.session = FakeSession()
        self.bot = build_bot(token='42:TEST')
        self.bot.session = self.session
        runtime.bot_username = 'nexus_test_bot'
        store.links._items.clear()
        store.songs._items.clear()
        store.limiter._hits.clear()
        store.busy._busy.clear()
        store.pdf_sessions._sessions.clear()
        self._update_id = 0
        self.downloaded = []  # file_ids fetched through bot.download

        async def fake_download(file, destination=None, timeout=30, **kwargs):
            file_id = file if isinstance(file, str) else file.file_id
            self.downloaded.append(file_id)
            with open(destination, 'wb') as fh:
                fh.write(_jpeg_bytes('red' if len(self.downloaded) % 2 else 'blue'))
        self.bot.download = fake_download

    # helpers
    def _user(self, uid=USER_ID):
        return {'id': uid, 'is_bot': False, 'first_name': 'Ali', 'username': 'ali'}

    async def feed_message(self, uid=USER_ID, **content):
        self._update_id += 1
        msg = {'message_id': self._update_id, 'date': int(time.time()), 'chat': {'id': uid, 'type': 'private'},
               'from': self._user(uid), **content}
        await self.dp.feed_update(self.bot, Update.model_validate({'update_id': self._update_id, 'message': msg}, context={'bot': self.bot}))

    async def feed_callback(self, data, uid=USER_ID, message_extra=None):
        self._update_id += 1
        msg = {'message_id': 900, 'date': int(time.time()), 'chat': {'id': uid, 'type': 'private'}, 'text': 'card', **(message_extra or {})}
        cb = {'id': f'cb{self._update_id}', 'from': self._user(uid), 'chat_instance': 'ci', 'data': data, 'message': msg}
        await self.dp.feed_update(self.bot, Update.model_validate({'update_id': self._update_id, 'callback_query': cb}, context={'bot': self.bot}))

    def keyboard_data(self, method):
        return [b.callback_data for row in method.reply_markup.inline_keyboard for b in row if b.callback_data]

    # tests
    async def test_start_registers_user_and_sends_welcome_banner(self):
        await self.feed_message(text='/start')
        welcome = self.session.named('SendPhoto')[-1]
        self.assertIn('NexusDown', welcome.caption)
        self.assertNotIsInstance(welcome.photo, str)  # first time: uploaded from assets/welcome.jpg
        self.assertTrue(await TelegramUser.objects.filter(telegram_id=USER_ID).aexists())

        await self.feed_message(text='/start')
        self.assertIsInstance(self.session.named('SendPhoto')[-1].photo, str)  # then re-sent by file_id

    @patch('telegram_bot.bot.media.is_safe_url', return_value=True)
    async def test_tiktok_link_is_sent_right_away_and_cached(self, _safe):
        def fake_direct(url, workdir, limit, filename=None, fallback_ext=''):
            return _fake_file(workdir, 'v.mp4')

        with patch('telegram_bot.bot.handlers.links.YtDlpService.inspect_url', return_value=TIKTOK_RESULT), \
                patch('telegram_bot.bot.media.download_direct', side_effect=fake_direct) as dl:
            await self.feed_message(text='https://vm.tiktok.com/ZM123/')
            self.assertEqual(dl.call_count, 1)
            video = self.session.named('SendVideo')[-1]
            self.assertIn('Funny cat', video.caption)
            self.assertIn('@nexus_test_bot', video.caption)
            self.assertTrue(any(d.startswith('z:') for d in self.keyboard_data(video)))

            # Same link again: re-sent by file_id, nothing downloaded.
            await self.feed_message(text='https://vm.tiktok.com/ZM123/')
            self.assertEqual(dl.call_count, 1)
            self.assertEqual(self.session.named('SendVideo')[-1].video, video_file_id(self.session, 0))

        self.assertEqual(await CachedTelegramFile.objects.acount(), 1)
        self.assertEqual(await DownloadRecord.objects.filter(guest_id=f'tg_{USER_ID}').acount(), 2)
        tracker = await DailySearchTracker.objects.aget(identifier=f'tg_{USER_ID}')
        self.assertEqual(tracker.search_count, 2)

    @patch('telegram_bot.bot.media.is_safe_url', return_value=True)
    async def test_youtube_link_shows_picker_and_downloads_choice(self, _safe):
        with patch('telegram_bot.bot.handlers.links.YtDlpService.inspect_url', return_value=YOUTUBE_RESULT):
            await self.feed_message(text='https://youtu.be/7wtfhZwyrcc')
        card = self.session.named('SendPhoto')[-1]
        buttons = self.keyboard_data(card)
        self.assertIn('Believer', card.caption)
        token = buttons[0].split(':')[1]
        labels = [b.text for row in card.reply_markup.inline_keyboard for b in row]
        self.assertTrue(labels[0].startswith('🔒'))  # 4K locked for free users

        # Locked option: alert only.
        await self.feed_callback(f'v:{token}:0')
        self.assertTrue(self.session.named('AnswerCallbackQuery')[-1].show_alert)

        def fake_video(url, opt, workdir, max_height, limit):
            self.assertEqual((opt['format_id'], max_height), ('18', 1080))
            return _fake_file(workdir, 'out.mp4')

        with patch('telegram_bot.bot.media.download_video', side_effect=fake_video):
            await self.feed_callback(f'v:{token}:2')
        self.assertEqual(len(self.session.named('SendVideo')), 1)
        self.assertFalse(store.busy._busy)

    def link_urls(self, method):
        return [b.url for row in method.reply_markup.inline_keyboard for b in row if b.url]

    @patch('telegram_bot.bot.media.is_safe_url', return_value=True)
    async def test_chosen_format_comes_with_a_browser_link(self, _safe):
        link_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, link_dir, True)
        self.addCleanup(share._by_key.clear)
        fake_video = patch('telegram_bot.bot.media.download_video',
                           side_effect=lambda url, opt, workdir, max_height, limit: _fake_file(workdir, 'out.mp4'))
        with override_settings(BOT_LINK_DIR=link_dir, BOT_LINK_BASE_URL='https://site.test/dl'):
            with patch('telegram_bot.bot.handlers.links.YtDlpService.inspect_url', return_value=YOUTUBE_RESULT):
                await self.feed_message(text='https://youtu.be/7wtfhZwyrcc')
            token = self.keyboard_data(self.session.named('SendPhoto')[-1])[0].split(':')[1]

            with fake_video:
                await self.feed_callback(f'v:{token}:2')
            [url] = self.link_urls(self.session.named('SendVideo')[-1])
            self.assertTrue(url.startswith('https://site.test/dl/'))
            folder, name = url.split('/')[-2:]
            self.assertEqual(name, 'Imagine%20Dragons%20-%20Believer.mp4')
            self.assertTrue(os.path.isfile(os.path.join(link_dir, folder, 'Imagine Dragons - Believer.mp4')))

            await self.feed_callback(f'v:{token}:2')  # re-sent from Telegram's cache: same link
            self.assertEqual(self.link_urls(self.session.named('SendVideo')[-1]), [url])

            share._by_key.clear()  # e.g. the bot restarted: the link is made on demand
            await self.feed_callback(f'v:{token}:2')
            self.assertIn(f'k:{token}:2', self.keyboard_data(self.session.named('SendVideo')[-1]))
            with fake_video:
                await self.feed_callback(f'k:{token}:2')
            self.assertEqual(len(self.link_urls(self.session.named('SendMessage')[-1])), 1)
            self.assertEqual(len(self.session.named('SendVideo')), 3)
            self.assertFalse(store.busy._busy)

    @patch('telegram_bot.bot.media.is_safe_url', return_value=True)
    async def test_too_big_for_telegram_is_given_as_a_link(self, _safe):
        link_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, link_dir, True)
        self.addCleanup(share._by_key.clear)
        with override_settings(BOT_LINK_DIR=link_dir, BOT_LINK_BASE_URL='https://site.test/dl', BOT_UPLOAD_LIMIT_MB=0):
            with patch('telegram_bot.bot.handlers.links.YtDlpService.inspect_url', return_value=YOUTUBE_RESULT):
                await self.feed_message(text='https://youtu.be/7wtfhZwyrcc')
            card = self.session.named('SendPhoto')[-1]
            token = self.keyboard_data(card)[0].split(':')[1]
            labels = [b.text for row in card.reply_markup.inline_keyboard for b in row]
            self.assertTrue(labels[2].startswith('🔗'))
            with patch('telegram_bot.bot.media.download_video',
                       side_effect=lambda url, opt, workdir, max_height, limit: _fake_file(workdir, 'out.mp4')):
                await self.feed_callback(f'v:{token}:2')
        self.assertEqual(self.session.named('SendVideo'), [])
        self.assertIn('brauzerda', self.session.texts()[-1])
        self.assertEqual(len(self.link_urls(self.session.named('SendMessage')[-1])), 1)

    async def test_old_link_folders_are_purged(self):
        link_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, link_dir, True)
        old, fresh = os.path.join(link_dir, 'old'), os.path.join(link_dir, 'fresh')
        os.makedirs(old)
        os.makedirs(fresh)
        stale = time.time() - 13 * 3600
        os.utime(old, (stale, stale))
        with override_settings(BOT_LINK_DIR=link_dir, BOT_LINK_HOURS=12):
            share.purge(force=True)
        self.assertEqual(os.listdir(link_dir), ['fresh'])

    @patch('telegram_bot.bot.media.is_safe_url', return_value=True)
    async def test_daily_limit_blocks_free_users(self, _safe):
        site = await sync_to_async(SiteSettings.load)()
        site.free_daily_limit = 0
        await site.asave()
        with patch('telegram_bot.bot.handlers.links.YtDlpService.inspect_url') as inspect:
            await self.feed_message(text='https://youtu.be/7wtfhZwyrcc')
            inspect.assert_not_called()
        self.assertIn('limit tugadi', self.session.texts()[-1])

    async def test_voice_is_recognized_and_mp3_sent(self):
        with patch('telegram_bot.bot.handlers.music.recognizer.recognize_file', new=AsyncMock(return_value=TRACK)):
            await self.feed_message(voice={'file_id': 'voice1', 'file_unique_id': 'uv', 'duration': 8, 'file_size': 9000})
        self.assertEqual(self.downloaded, ['voice1'])
        card = self.session.named('SendPhoto')[-1]
        self.assertIn('Believer', card.caption)
        self.assertIn('Evolve', card.caption)
        mp3_button = next(d for d in self.keyboard_data(card) if d.startswith('m:'))
        user = await TelegramUser.objects.aget(telegram_id=USER_ID)
        self.assertEqual(user.shazam_count, 1)

        def fake_audio(url, workdir, limit, title=None, artist=None, direct_url=None, prefer_direct=False):
            self.assertEqual((url, title, artist), ('https://www.youtube.com/watch?v=abc', 'Believer', 'Imagine Dragons'))
            return _fake_file(workdir, 'Believer.mp3')

        results = [{'id': 'abc', 'title': 'Believer', 'uploader': 'ID', 'duration': 200, 'url': 'https://www.youtube.com/watch?v=abc'}]
        with patch('telegram_bot.bot.media.search_youtube', return_value=results), \
                patch('telegram_bot.bot.media.download_audio', side_effect=fake_audio), \
                patch('telegram_bot.bot.media.make_thumbnail', return_value=None):
            await self.feed_callback(mp3_button)
        audio = self.session.named('SendAudio')[-1]
        self.assertEqual((audio.title, audio.performer), ('Believer', 'Imagine Dragons'))
        self.assertEqual(await CachedTelegramFile.objects.acount(), 2)  # by ISRC and by YouTube id

    async def test_unrecognized_voice(self):
        with patch('telegram_bot.bot.handlers.music.recognizer.recognize_file', new=AsyncMock(return_value=None)):
            await self.feed_message(voice={'file_id': 'voice1', 'file_unique_id': 'uv', 'duration': 8})
        self.assertIn('aniqlanmadi', self.session.texts()[-1])

    async def test_text_search_lists_results(self):
        results = [{'id': f'id{i}', 'title': f'Song {i}', 'uploader': 'X', 'duration': 180, 'url': f'https://www.youtube.com/watch?v=id{i}'} for i in range(3)]
        with patch('telegram_bot.bot.media.search_youtube', return_value=results):
            await self.feed_message(text='Shahzoda Ayt')
        edit = self.session.named('EditMessageText')[-1]
        self.assertIn('Song 2', edit.text)
        self.assertEqual(len(self.keyboard_data(edit)), 3)

    async def test_photos_to_pdf(self):
        with patch.object(pdf_handlers, 'STATUS_DELAY', 0.01):
            for i in range(3):
                await self.feed_message(photo=[{'file_id': f'ph{i}', 'file_unique_id': f'u{i}', 'width': 40, 'height': 60, 'file_size': 500}])
            await asyncio.sleep(0.1)
        status = [c for c in self.session.named('SendMessage') if 'rasm qabul qilindi' in c.text]
        self.assertEqual(len(status), 1)  # one answer per burst, not per photo
        self.assertIn('3', status[0].text)

        await self.feed_callback('pdf:a4')
        document = self.session.named('SendDocument')[-1]
        self.assertTrue(document.document.filename.endswith('.pdf'))
        self.assertEqual(self.downloaded, ['ph0', 'ph1', 'ph2'])
        self.assertIsNone(store.pdf_sessions.get(USER_ID))

    async def test_admin_commands(self):
        await self.feed_message(uid=ADMIN_ID, text='/start')
        admin = await TelegramUser.objects.aget(telegram_id=ADMIN_ID)
        self.assertTrue(admin.is_premium_active)  # admins are premium without a grant
        self.assertIsNone((await repo.quota(admin))['limit'])
        await self.feed_message(text='/start')  # USER_ID exists now
        await self.feed_message(uid=ADMIN_ID, text='/stats')
        self.assertIn('Foydalanuvchilar: <b>2</b>', self.session.texts()[-1])
        await self.feed_message(uid=ADMIN_ID, text=f'/premium_add {USER_ID} 30')
        user = await TelegramUser.objects.aget(telegram_id=USER_ID)
        self.assertTrue(user.is_premium_active)
        await self.feed_message(uid=ADMIN_ID, text='/setlimit 7')
        self.assertEqual((await sync_to_async(SiteSettings.load)()).free_daily_limit, 7)

    async def test_admin_gives_and_takes_premium_by_picking_an_account(self):
        await self.feed_message(uid=ADMIN_ID, text='/admin')
        menu = self.session.named('SendMessage')[-1].reply_markup
        give, take = menu.keyboard[0]
        self.assertEqual((give.request_users.request_id, take.request_users.request_id), (1, 2))

        picked = {'user_id': 555, 'first_name': 'Ali', 'username': 'ali_uz'}
        await self.feed_message(uid=ADMIN_ID, users_shared={'request_id': 1, 'users': [picked]})
        periods = self.keyboard_data(self.session.named('SendMessage')[-1])
        self.assertIn('Ali (@ali_uz)', self.session.texts()[-1])
        thirty = next(d for d in periods if d.endswith(':30'))

        await self.feed_callback(thirty, uid=ADMIN_ID)  # never opened the bot: a record is made for them
        user = await TelegramUser.objects.aget(telegram_id=555)
        self.assertTrue(user.is_premium_active)
        self.assertEqual(user.username, 'ali_uz')
        self.assertEqual(self.session.named('SendMessage')[-1].chat_id, 555)  # the user is told
        self.assertIn('Premium berildi', self.session.texts()[-1])

        await self.feed_callback(thirty, uid=ADMIN_ID)  # a second month is added on top
        user = await TelegramUser.objects.aget(telegram_id=555)
        self.assertGreater(user.premium_expires_at, timezone.now() + timedelta(days=59))

        await self.feed_message(uid=ADMIN_ID, users_shared={'request_id': 2, 'users': [picked]})
        self.assertFalse((await TelegramUser.objects.aget(telegram_id=555)).is_premium_active)

        await self.feed_message(uid=ADMIN_ID, text='/premium_add @ali_uz')  # by username, forever
        user = await TelegramUser.objects.aget(telegram_id=555)
        self.assertTrue(user.is_premium_active)
        self.assertIsNone(user.premium_expires_at)

    async def test_non_admin_cannot_use_admin_commands(self):
        await self.feed_message(text='/stats')
        self.assertNotIn('Statistika', self.session.texts()[-1])
        token = store.admin_picks.put({'id': USER_ID, 'name': 'Me', 'username': ''})
        await self.feed_callback(f'pa:{token}:0')
        self.assertFalse(await TelegramUser.objects.filter(telegram_id=USER_ID, is_premium=True).aexists())

    async def test_banned_user_is_ignored(self):
        await TelegramUser.objects.acreate(telegram_id=USER_ID, is_banned=True)
        await self.feed_message(text='/start')
        self.assertEqual(self.session.texts(), [])
        self.assertEqual(self.session.named('SendPhoto'), [])


def video_file_id(session, index):
    """file_id of the index-th video the fake API returned."""
    for n, call in enumerate(session.calls, 1):
        if type(call).__name__ == 'SendVideo':
            if index == 0:
                return f'vid{n}'
            index -= 1
    return None
