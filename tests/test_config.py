"""Tests for openclaw_pet.config module."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from openclaw_pet import config


@pytest.fixture(autouse=True)
def _isolate_paths(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "_OPENCLAW_CONFIG", tmp_path / "openclaw.json")
    monkeypatch.setattr(config, "_OPENCLAW_SESSIONS", tmp_path / "sessions")
    monkeypatch.setattr(config, "_PET_PREFS", tmp_path / "prefs.json")


class TestLoadOpenclawConfig:
    def test_valid_config(self, tmp_path):
        config._OPENCLAW_CONFIG.write_text(json.dumps({
            "gateway": {"port": 9999, "auth": {"token": "abc"}},
            "agents": {"defaults": {"model": {"primary": "gpt-4"}}},
        }), encoding="utf-8")
        result = config.load_openclaw_config()
        assert result == {"port": 9999, "token": "abc", "model": "gpt-4"}

    def test_missing_file(self):
        result = config.load_openclaw_config()
        assert result == {"port": 18789, "token": "", "model": ""}

    def test_malformed_json(self):
        config._OPENCLAW_CONFIG.write_text("not json", encoding="utf-8")
        result = config.load_openclaw_config()
        assert result == {"port": 18789, "token": "", "model": ""}

    def test_missing_keys(self):
        config._OPENCLAW_CONFIG.write_text("{}", encoding="utf-8")
        result = config.load_openclaw_config()
        assert result["port"] == 18789
        assert result["token"] == ""


class TestGetLatestSessionKey:
    def test_no_sessions_dir(self):
        assert config.get_latest_session_key() == "agent:main:pet"

    def test_valid_session(self):
        sessions = config._OPENCLAW_SESSIONS
        sessions.mkdir(parents=True)
        data = json.dumps({"type": "session", "id": "s123"})
        (sessions / "sess.jsonl").write_text(data + "\n", encoding="utf-8")
        assert config.get_latest_session_key() == "agent:main:openai:s123"

    def test_skips_trajectory(self):
        sessions = config._OPENCLAW_SESSIONS
        sessions.mkdir(parents=True)
        data = json.dumps({"type": "session", "id": "s1"})
        (sessions / "x.trajectory.jsonl").write_text(data + "\n", encoding="utf-8")
        assert config.get_latest_session_key() == "agent:main:pet"


class TestPrefs:
    def test_load_defaults_when_missing(self):
        prefs = config.load_prefs()
        assert prefs["size"] == "M"
        assert prefs["poll_interval_ms"] == 5000

    def test_save_and_load_roundtrip(self):
        config.save_prefs({"size": "L", "x": 100})
        prefs = config.load_prefs()
        assert prefs["size"] == "L"
        assert prefs["x"] == 100
        assert prefs["poll_interval_ms"] == 5000  # default merged

    def test_load_malformed(self):
        config._PET_PREFS.parent.mkdir(parents=True, exist_ok=True)
        config._PET_PREFS.write_text("bad", encoding="utf-8")
        prefs = config.load_prefs()
        assert prefs == dict(config.DEFAULTS)
