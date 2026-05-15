"""Background thread that polls OpenClaw gateway health."""

from __future__ import annotations

import threading
import urllib.error
import urllib.request

from PyQt6.QtCore import QObject, pyqtSignal

from .logging_setup import get_logger

logger = get_logger("poller")


class StatusPoller(QObject):
    state_changed = pyqtSignal(str)
    interval_changed = pyqtSignal(int)

    def __init__(self, api_url: str, token: str) -> None:
        super().__init__()
        self._api_url = api_url
        self._token = token
        self._stop_event = threading.Event()
        self._stable_count = 0
        self._base_interval = 5000
        self._current_interval = 5000

    def set_base_interval(self, ms: int) -> None:
        self._base_interval = ms
        self._current_interval = ms
        self._stable_count = 0

    def poll(self) -> None:
        if self._stop_event.is_set():
            return
        try:
            headers: dict[str, str] = {}
            if self._token:
                headers["Authorization"] = f"Bearer {self._token}"
            req = urllib.request.Request(
                f"{self._api_url}/health", headers=headers
            )
            with urllib.request.urlopen(req, timeout=3) as resp:
                if resp.status < 400:
                    new_state = "idle"
                else:
                    new_state = "error"
        except (urllib.error.URLError, OSError):
            logger.debug("Health check failed for %s", self._api_url)
            new_state = "error"

        self.state_changed.emit(new_state)

        if new_state == "idle":
            self._stable_count += 1
            if self._stable_count >= 3:
                new_interval = min(self._current_interval * 2, 30000)
                if new_interval != self._current_interval:
                    self._current_interval = new_interval
                    self.interval_changed.emit(new_interval)
        else:
            if self._current_interval != self._base_interval:
                self._current_interval = self._base_interval
                self.interval_changed.emit(self._base_interval)
            self._stable_count = 0

    def stop(self) -> None:
        self._stop_event.set()
