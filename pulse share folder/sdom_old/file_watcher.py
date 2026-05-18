"""
file_watcher.py
===============
Monitors the input folder (C:\\aspicepulse\\input\\) for changes to the
Excel data files and automatically invalidates the in-memory data cache
so the next dashboard request loads fresh data.

A simple integer version counter is also bumped on every change.
The /api/data-version route exposes this counter so the dashboard's
JavaScript can poll for changes and trigger a UI reload only when
something actually changed — replacing the old blind 5-minute reload.

Public API
----------
    start_watcher()         -> None   (call once at server startup)
    get_data_version()      -> int    (current version number)
"""

import os
import threading
import time

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from config import EXCEL_FILES

# ---------------------------------------------------------------------------
# The names (basename) of the files we care about
# ---------------------------------------------------------------------------
_WATCHED_NAMES = {os.path.basename(f) for f in EXCEL_FILES}
_INPUT_DIR     = os.path.dirname(EXCEL_FILES[0])   # C:\aspicepulse\input

# ---------------------------------------------------------------------------
# Version counter — module-level, shared across all threads
# ---------------------------------------------------------------------------
_version      = 0
_version_lock = threading.Lock()


def get_data_version() -> int:
    """Return the current data version (incremented each time a file changes)."""
    with _version_lock:
        return _version


def _bump_version() -> None:
    global _version
    with _version_lock:
        _version += 1


# ---------------------------------------------------------------------------
# Watchdog event handler
# ---------------------------------------------------------------------------

class _InputFolderHandler(FileSystemEventHandler):
    """React to file-system events inside the input folder."""

    def _is_relevant(self, path: str) -> bool:
        return os.path.basename(path) in _WATCHED_NAMES

    def _handle(self, event_type: str, path: str) -> None:
        if self._is_relevant(path):
            print(f"[file_watcher] {event_type}: {path} — invalidating cache")
            # Import here to avoid a circular import at module load time
            from data_loader import invalidate_cache
            invalidate_cache()
            _bump_version()

    def on_modified(self, event):
        if not event.is_directory:
            self._handle('modified', event.src_path)

    def on_created(self, event):
        if not event.is_directory:
            self._handle('created', event.src_path)

    def on_moved(self, event):
        # Covers the case where a temp file is atomically renamed into place
        if not event.is_directory:
            self._handle('moved→', event.dest_path)


# ---------------------------------------------------------------------------
# Public start function — run once at server startup in a daemon thread
# ---------------------------------------------------------------------------
_observer: Observer | None = None


def start_watcher() -> None:
    """
    Start a background thread that watches the input folder for changes.

    Safe to call multiple times — subsequent calls are no-ops.
    """
    global _observer
    if _observer is not None:
        return  # already running

    os.makedirs(_INPUT_DIR, exist_ok=True)

    handler  = _InputFolderHandler()
    _observer = Observer()
    _observer.schedule(handler, path=_INPUT_DIR, recursive=False)
    _observer.daemon = True   # thread dies with the main process
    _observer.start()
    print(f"[file_watcher] Watching {_INPUT_DIR} for changes ...")
