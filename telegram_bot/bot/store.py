"""In-process state of the bot. It runs as one polling process, so plain dicts are enough;
everything here is disposable (a restart only expires the inline buttons already sent)."""

import secrets
import time
from collections import OrderedDict, defaultdict, deque


class TTLStore:
    """Short tokens for callback_data (Telegram allows only 64 bytes there)."""

    def __init__(self, ttl_seconds=6 * 3600, max_items=3000):
        self.ttl = ttl_seconds
        self.max_items = max_items
        self._items = OrderedDict()

    def put(self, value):
        self._evict()
        token = secrets.token_urlsafe(6)
        while token in self._items:
            token = secrets.token_urlsafe(6)
        self._items[token] = (time.monotonic(), value)
        return token

    def get(self, token):
        item = self._items.get(token)
        if not item:
            return None
        created, value = item
        if time.monotonic() - created > self.ttl:
            self._items.pop(token, None)
            return None
        return value

    def _evict(self):
        now = time.monotonic()
        while self._items:
            token, (created, _) = next(iter(self._items.items()))
            if len(self._items) >= self.max_items or now - created > self.ttl:
                self._items.popitem(last=False)
            else:
                break

    def __len__(self):
        return len(self._items)


class RateLimiter:
    """Sliding-window counter: hit() returns True once `limit` hits happened within `window`."""

    def __init__(self):
        self._hits = defaultdict(deque)

    def hit(self, key, limit, window=3600):
        now = time.monotonic()
        hits = self._hits[key]
        while hits and now - hits[0] > window:
            hits.popleft()
        if len(hits) >= limit:
            return True
        hits.append(now)
        return False


class BusyUsers:
    """One heavy job (download, Shazam, PDF) per user at a time."""

    def __init__(self):
        self._busy = set()

    def try_acquire(self, user_id):
        if user_id in self._busy:
            return False
        self._busy.add(user_id)
        return True

    def release(self, user_id):
        self._busy.discard(user_id)


class PdfSession:
    def __init__(self):
        self.files = []          # Telegram file_ids, in the order received
        self.status_message_id = None
        self.version = 0         # bumped per image; only the newest debounced status update posts
        self.touched = time.monotonic()


class PdfSessions:
    TTL = 3600

    def __init__(self):
        self._sessions = {}

    def get(self, user_id, create=False):
        session = self._sessions.get(user_id)
        if session and time.monotonic() - session.touched > self.TTL:
            self._sessions.pop(user_id, None)
            session = None
        if session is None and create:
            session = self._sessions[user_id] = PdfSession()
        if session:
            session.touched = time.monotonic()
        return session

    def drop(self, user_id):
        return self._sessions.pop(user_id, None)


links = TTLStore()       # inspected links: {'url', 'result', 'options', ...}
songs = TTLStore()       # Shazam matches and search results
admin_picks = TTLStore(ttl_seconds=3600, max_items=200)  # accounts an admin picked, awaiting a premium period
limiter = RateLimiter()
busy = BusyUsers()
pdf_sessions = PdfSessions()
