"""Browser download links for files the bot fetched.

A file is moved to BOT_LINK_DIR/<random>/<name> and served straight by the web server as
BOT_LINK_BASE_URL/<random>/<name>. No Django or PHP sits in between, so big files and resumed
downloads work. The random 22-character folder name makes a link unguessable, and folders
older than BOT_LINK_HOURS are deleted. Links are off while either setting is empty.
"""

import os
import secrets
import shutil
import threading
import time
from urllib.parse import quote

from django.conf import settings

from . import media

# Anything else is saved as .bin, so a strange extension can never be run by the web server.
SAFE_EXTS = {'.mp4', '.webm', '.mkv', '.mov', '.m4v', '.3gp', '.mp3', '.m4a', '.ogg', '.opus',
             '.jpg', '.jpeg', '.png', '.webp', '.gif', '.pdf'}
PURGE_EVERY = 600  # seconds

_by_key = {}  # cache key -> folder, so a video re-sent from Telegram's cache reuses its link
_lock = threading.Lock()
_last_purge = 0.0


def enabled():
    return bool(settings.BOT_LINK_DIR and settings.BOT_LINK_BASE_URL)


def _url(folder, name):
    return f"{settings.BOT_LINK_BASE_URL}/{os.path.basename(folder)}/{quote(name, safe='')}"


def publish(path, title, key=None):
    """Move a downloaded file into the public folder. Returns (new_path, url)."""
    purge()
    ext = os.path.splitext(path)[1].lower()
    name = media.safe_filename(title or 'nexusdown') + (ext if ext in SAFE_EXTS else '.bin')
    folder = os.path.join(settings.BOT_LINK_DIR, secrets.token_urlsafe(16))
    os.makedirs(folder)
    target = os.path.join(folder, name)
    shutil.move(path, target)
    os.chmod(folder, 0o755)  # the web server reads these as another user
    os.chmod(target, 0o644)
    if key:
        with _lock:
            _by_key[key] = folder
    return target, _url(folder, name)


def existing(key):
    """(path, url) of an earlier link for this cache key that still exists (its lifetime restarts), else None."""
    with _lock:
        folder = _by_key.get(key)
    if not folder or not os.path.isdir(folder):
        return None
    files = [entry.name for entry in os.scandir(folder) if entry.is_file()]
    if not files:
        return None
    os.utime(folder)
    return os.path.join(folder, files[0]), _url(folder, files[0])


def purge(force=False):
    """Delete link folders older than BOT_LINK_HOURS (at most every few minutes unless forced)."""
    global _last_purge
    now = time.time()
    root = settings.BOT_LINK_DIR
    if not root or (not force and now - _last_purge < PURGE_EVERY):
        return
    _last_purge = now
    if not os.path.isdir(root):
        return
    cutoff = now - settings.BOT_LINK_HOURS * 3600
    for entry in os.scandir(root):
        if entry.is_dir() and entry.stat().st_mtime < cutoff:
            shutil.rmtree(entry.path, ignore_errors=True)
    with _lock:
        for key in [k for k, folder in _by_key.items() if not os.path.isdir(folder)]:
            del _by_key[key]
