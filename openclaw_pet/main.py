"""Entry point for OpenClaw Desktop Pet."""

from __future__ import annotations

import shutil
import signal
import subprocess
import sys
import urllib.error
import urllib.request

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from .config import get_api_url, get_token
from .local_server import start_local_server
from .logging_setup import setup_logging, get_logger
from .pet_window import PetWindow

logger = get_logger("main")

_GATEWAY_PROCESS: subprocess.Popen | None = None


def _gateway_is_alive(api_url: str, token: str) -> bool:
    try:
        headers: dict[str, str] = {"Connection": "close"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(f"{api_url}/health", headers=headers)
        with urllib.request.urlopen(req, timeout=3) as resp:
            return resp.status < 400
    except Exception:
        return False


def _ensure_gateway(api_url: str, token: str) -> None:
    global _GATEWAY_PROCESS
    if _gateway_is_alive(api_url, token):
        logger.info("Gateway already running at %s", api_url)
        return

    openclaw = shutil.which("openclaw")
    if not openclaw:
        logger.warning("openclaw not found in PATH, cannot auto-start gateway")
        return

    logger.info("Gateway not responding, starting openclaw gateway...")
    _GATEWAY_PROCESS = subprocess.Popen(
        [openclaw, "gateway"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


_gateway_check_count = 0


def _check_gateway_ready(api_url: str, token: str) -> None:
    global _gateway_check_count
    _gateway_check_count += 1
    if _gateway_is_alive(api_url, token):
        logger.info("Gateway started successfully (pid=%d)", _GATEWAY_PROCESS.pid)
        return
    if _gateway_check_count < 10:
        QTimer.singleShot(1000, lambda: _check_gateway_ready(api_url, token))
    else:
        logger.warning("Gateway started but not yet responding after 10s")


def main() -> None:
    setup_logging()

    try:
        api_url = get_api_url()
        token = get_token()

        _ensure_gateway(api_url, token)
        start_local_server(api_url, token)

        app = QApplication.instance() or QApplication(sys.argv)
        app.setQuitOnLastWindowClosed(False)

        if _GATEWAY_PROCESS:
            QTimer.singleShot(1000, lambda: _check_gateway_ready(api_url, token))

        window = PetWindow()
        window.show()
        window.raise_()

        signal.signal(signal.SIGINT, lambda *_: app.quit())
        app.aboutToQuit.connect(_cleanup_gateway)
        sys.exit(app.exec())
    except Exception:
        logger.critical("Unhandled exception", exc_info=True)
        raise


def _cleanup_gateway() -> None:
    if _GATEWAY_PROCESS and _GATEWAY_PROCESS.poll() is None:
        logger.info("Stopping gateway (pid=%d)", _GATEWAY_PROCESS.pid)
        _GATEWAY_PROCESS.terminate()


if __name__ == "__main__":
    main()
