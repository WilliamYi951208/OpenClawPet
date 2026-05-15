"""Watch OpenClaw session files for activity and emit signals."""

from __future__ import annotations

import json
from pathlib import Path

from PyQt6.QtCore import QFileSystemWatcher, QObject, QTimer, pyqtSignal

from .logging_setup import get_logger

logger = get_logger("activity")

_SESSIONS_DIR = Path.home() / ".openclaw" / "agents" / "main" / "sessions"


class ActivityWatcher(QObject):
    activity = pyqtSignal(str)  # "user_message" or "assistant_message"

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._last_sizes: dict[str, int] = {}
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(1000)
        self._debounce.timeout.connect(self._process_changes)
        self._pending_files: list[str] = []

        self._watcher = QFileSystemWatcher(self)
        if _SESSIONS_DIR.exists():
            self._watcher.addPath(str(_SESSIONS_DIR))
            for f in _SESSIONS_DIR.glob("*.jsonl"):
                if ".trajectory" not in f.name:
                    self._watcher.addPath(str(f))
                    self._last_sizes[str(f)] = f.stat().st_size
        self._watcher.directoryChanged.connect(self._on_dir_changed)
        self._watcher.fileChanged.connect(self._on_file_changed)

    def _on_dir_changed(self, path: str) -> None:
        current_files: set[str] = set()
        for f in _SESSIONS_DIR.glob("*.jsonl"):
            fp = str(f)
            if ".trajectory" not in f.name:
                current_files.add(fp)
                if fp not in self._last_sizes:
                    self._watcher.addPath(fp)
                    self._last_sizes[fp] = 0

        stale = [k for k in self._last_sizes if k not in current_files]
        for k in stale:
            self._watcher.removePath(k)
            del self._last_sizes[k]

    def _on_file_changed(self, path: str) -> None:
        if path not in self._pending_files:
            self._pending_files.append(path)
        self._debounce.start()

    def _process_changes(self) -> None:
        files = self._pending_files[:]
        self._pending_files.clear()
        for path in files:
            self._read_new_lines(path)

    def _read_new_lines(self, path: str) -> None:
        try:
            p = Path(path)
            if not p.exists():
                return
            size = p.stat().st_size
            old_size = self._last_sizes.get(path, 0)
            if size <= old_size:
                self._last_sizes[path] = size
                return
            with p.open("r", encoding="utf-8") as f:
                f.seek(old_size)
                new_data = f.read()
            self._last_sizes[path] = size

            for line in new_data.strip().split("\n"):
                if not line:
                    continue
                entry = json.loads(line)
                if entry.get("type") != "message":
                    continue
                msg = entry.get("message", {})
                role = msg.get("role", "")
                if role == "user":
                    self.activity.emit("user_message")
                elif role == "assistant":
                    self.activity.emit("assistant_message")
        except Exception:
            logger.debug("Failed to read activity from %s", path, exc_info=True)
