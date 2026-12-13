"""Song recognition (Shazam) through shazamio.

The bot cuts 12-second 16 kHz mono windows out of any audio/video with ffmpeg (Telegram
voice notes are Ogg/Opus, which the fingerprinting library can't decode by itself) and
asks Shazam about each window until one matches."""

import asyncio
import logging

from aiohttp_retry import ExponentialRetry
from shazamio import Shazam
from shazamio.client import HTTPClient

from . import media

log = logging.getLogger(__name__)

WINDOW_SECONDS = 12  # what Shazam's own clients send; 15 s and longer never match


def clip_offsets(duration):
    """Where to sample a file of `duration` seconds, most promising first (at most 3 tries)."""
    if duration <= WINDOW_SECONDS + 3:
        return [0.0]
    if duration <= 40:
        return [0.0, max(duration / 2 - WINDOW_SECONDS / 2, 0.0)]
    # Long tracks and videos: intros are often silent or speech, so start mid-song.
    return [round(duration * 0.35, 2), round(duration * 0.6, 2), 0.0]


def parse_track(answer):
    """The fields the bot shows, or None when Shazam found nothing."""
    track = (answer or {}).get('track')
    if not answer or not answer.get('matches') or not track:
        return None
    metadata = {}
    for section in track.get('sections') or []:
        if section.get('type') == 'SONG':
            for item in section.get('metadata') or []:
                if item.get('title') and item.get('text'):
                    metadata[item['title'].lower()] = item['text']
    images = track.get('images') or {}
    apple_url = None
    for option in ((track.get('hub') or {}).get('options') or []):
        for action in option.get('actions') or []:
            uri = action.get('uri') or ''
            if uri.startswith('https://music.apple.com') or uri.startswith('https://itunes.apple.com'):
                apple_url = uri
                break
        if apple_url:
            break
    return {
        'title': track.get('title') or 'Nomaʼlum',
        'artist': track.get('subtitle') or '',
        'album': metadata.get('album'),
        'year': metadata.get('released'),
        'label': metadata.get('label'),
        'genre': (track.get('genres') or {}).get('primary'),
        'cover': images.get('coverarthq') or images.get('coverart') or images.get('background'),
        'shazam_url': track.get('url'),
        'apple_url': apple_url,
        'isrc': track.get('isrc'),
    }


class SongRecognizer:
    def __init__(self):
        self._http = None
        self._shazam = None

    def _client(self):
        if self._shazam is None:
            # shazamio's default retries 20 times on 429/5xx; a chat user won't wait that long.
            self._http = HTTPClient(retry_options=ExponentialRetry(
                attempts=3, max_timeout=8, statuses={500, 502, 503, 504, 429}))
            self._shazam = Shazam(language='en-US', endpoint_country='UZ', http_client=self._http)
        return self._shazam

    async def recognize_bytes(self, wav_bytes):
        answer = await asyncio.wait_for(self._client().recognize(wav_bytes), timeout=40)
        return parse_track(answer)

    async def recognize_file(self, path):
        """Track dict for the audio in `path` (any format ffmpeg reads), or None."""
        info = await asyncio.to_thread(media.probe, path)
        for offset in clip_offsets(info['duration']):
            try:
                wav = await asyncio.to_thread(media.clip_wav, path, offset, WINDOW_SECONDS)
            except media.DownloadError:
                continue
            try:
                track = await self.recognize_bytes(wav)
            except Exception:
                log.exception("Shazam request failed")
                continue
            if track:
                return track
        return None

    async def close(self):
        if self._http is not None:
            await self._http.close()
            self._http = self._shazam = None


recognizer = SongRecognizer()
