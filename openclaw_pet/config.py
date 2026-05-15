"""Configuration — reads OpenClaw gateway settings and pet preferences."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .logging_setup import get_logger

logger = get_logger("config")

_OPENCLAW_CONFIG = Path.home() / ".openclaw" / "openclaw.json"
_OPENCLAW_SESSIONS = Path.home() / ".openclaw" / "agents" / "main" / "sessions"
_PET_PREFS = Path.home() / ".openclaw_pet" / "prefs.json"

DEFAULTS: dict[str, Any] = {
    "size": "M",
    "poll_interval_ms": 5000,
    "chat_history_limit": 50,
    "auto_sleep_seconds": 120,
    "error_reset_seconds": 8,
    "chat_width": 380,
    "chat_height": 520,
    "chat_theme": "",
    "pet_model": "",
}


def load_openclaw_config() -> dict[str, Any]:
    try:
        data = json.loads(_OPENCLAW_CONFIG.read_text(encoding="utf-8"))
        gw = data.get("gateway", {})
        agents = data.get("agents", {}).get("defaults", {})
        model = agents.get("model", {}).get("primary", "")
        return {
            "port": gw.get("port", 18789),
            "token": gw.get("auth", {}).get("token", ""),
            "model": model,
        }
    except FileNotFoundError:
        logger.warning("OpenClaw config not found: %s", _OPENCLAW_CONFIG)
        return {"port": 18789, "token": "", "model": ""}
    except (json.JSONDecodeError, KeyError) as e:
        logger.error("Failed to parse OpenClaw config: %s", e)
        return {"port": 18789, "token": "", "model": ""}


def get_api_url() -> str:
    cfg = load_openclaw_config()
    return f"http://localhost:{cfg['port']}"


def get_token() -> str:
    return load_openclaw_config()["token"]


def get_latest_session_key() -> str:
    """Find the most recent ClawX session and return its agent session key."""
    try:
        jsonl_files = sorted(
            _OPENCLAW_SESSIONS.glob("*.jsonl"),
            key=lambda f: f.stat().st_mtime,
            reverse=True,
        )
        for f in jsonl_files:
            if ".trajectory" in f.name:
                continue
            first_line = f.read_text(encoding="utf-8").split("\n", 1)[0]
            data = json.loads(first_line)
            if data.get("type") == "session" and data.get("id"):
                return f"agent:main:openai:{data['id']}"
    except FileNotFoundError:
        logger.debug("Sessions directory not found: %s", _OPENCLAW_SESSIONS)
    except (json.JSONDecodeError, OSError) as e:
        logger.warning("Failed to read session files: %s", e)
    return "agent:main:pet"


def load_prefs() -> dict[str, Any]:
    try:
        if _PET_PREFS.exists():
            saved = json.loads(_PET_PREFS.read_text(encoding="utf-8"))
            return {**DEFAULTS, **saved}
    except FileNotFoundError:
        pass
    except (json.JSONDecodeError, OSError) as e:
        logger.warning("Failed to load preferences: %s", e)
    return dict(DEFAULTS)


def save_prefs(prefs: dict[str, Any]) -> None:
    try:
        _PET_PREFS.parent.mkdir(parents=True, exist_ok=True)
        _PET_PREFS.write_text(
            json.dumps(prefs, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except OSError as e:
        logger.error("Failed to save preferences: %s", e)
