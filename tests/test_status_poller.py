"""Tests for openclaw_pet.status_poller module."""

from __future__ import annotations

import threading
from unittest.mock import patch, MagicMock

import pytest

from openclaw_pet.status_poller import StatusPoller


@pytest.fixture
def poller():
    return StatusPoller("http://localhost:18789", "test-token")


class TestPoll:
    def test_emits_idle_on_success(self, poller):
        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_resp.__enter__ = lambda s: mock_resp
        mock_resp.__exit__ = MagicMock(return_value=False)

        signals = []
        poller.state_changed.connect(signals.append)

        with patch("urllib.request.urlopen", return_value=mock_resp):
            poller.poll()

        assert signals == ["idle"]

    def test_emits_error_on_failure(self, poller):
        signals = []
        poller.state_changed.connect(signals.append)

        with patch("urllib.request.urlopen", side_effect=OSError("refused")):
            poller.poll()

        assert signals == ["error"]

    def test_does_not_poll_after_stop(self, poller):
        signals = []
        poller.state_changed.connect(signals.append)
        poller.stop()
        poller.poll()
        assert signals == []


class TestStopThreadSafety:
    def test_stop_from_another_thread(self, poller):
        poller.stop()
        assert poller._stop_event.is_set()

        def stop_in_thread():
            poller.stop()

        t = threading.Thread(target=stop_in_thread)
        t.start()
        t.join(timeout=1)
        assert poller._stop_event.is_set()
