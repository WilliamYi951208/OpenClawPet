"""Floating chat panel window with open/close animation."""

from __future__ import annotations

import json

from PyQt6.QtCore import Qt, QUrl, QPropertyAnimation, QEasingCurve
from PyQt6.QtWidgets import QApplication, QVBoxLayout, QWidget
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PyQt6.QtWebEngineWidgets import QWebEngineView

from .config import load_openclaw_config, load_prefs, DEFAULTS
from .local_server import get_local_port

CHAT_MARGIN = 8
_COLLAPSED_H = 48


class ChatPanel(QWidget):
    def __init__(self, api_url: str, token: str, *, profile: QWebEngineProfile | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self._api_url = api_url
        self._token = token
        self._collapsed = False
        self._loaded = False
        self._profile = profile

        prefs = load_prefs()
        self._chat_w = prefs.get("chat_width", DEFAULTS["chat_width"])
        self._chat_h = prefs.get("chat_height", DEFAULTS["chat_height"])

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(self._chat_w, self._chat_h)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._web = QWebEngineView(self)
        if self._profile:
            self._web.setPage(QWebEnginePage(self._profile, self._web))
        self._web.setStyleSheet("border-radius: 16px; background: #0c0e12;")
        layout.addWidget(self._web)

        self._web.page().titleChanged.connect(self._on_title_changed)
        self._web.loadFinished.connect(self._inject_config)

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        port = get_local_port()
        self._web.load(QUrl(f"http://127.0.0.1:{port}/chat.html"))

    def _on_title_changed(self, title: str) -> None:
        if title == "collapsed":
            self._set_collapsed(True)
        elif title == "expanded":
            self._set_collapsed(False)

    def _inject_config(self, ok: bool):
        if ok:
            cfg = load_openclaw_config()
            prefs = load_prefs()
            pet_model = prefs.get("pet_model", DEFAULTS["pet_model"])
            model = pet_model or cfg.get("model", "")
            history_limit = prefs.get("chat_history_limit", DEFAULTS["chat_history_limit"])
            theme = prefs.get("chat_theme", DEFAULTS["chat_theme"])
            js = (
                f"initConfig({json.dumps(self._api_url)},"
                f" {json.dumps(self._token)},"
                f" 'agent:main:pet',"
                f" {json.dumps(model)},"
                f" {json.dumps(history_limit)});"
                f" setTheme({json.dumps(theme)});"
            )
            self._web.page().runJavaScript(js)

    def _set_collapsed(self, collapsed: bool) -> None:
        self._collapsed = collapsed
        h = _COLLAPSED_H if collapsed else self._chat_h
        self.setFixedSize(self._chat_w, h)

    def set_theme(self, theme: str) -> None:
        self._web.page().runJavaScript(f"setTheme({json.dumps(theme)});")

    def reposition(self, pet_rect):
        screen = QApplication.primaryScreen().availableGeometry()
        h = _COLLAPSED_H if self._collapsed else self._chat_h
        px = pet_rect.x() + pet_rect.width() // 2 - self._chat_w // 2
        px = max(screen.x(), min(px, screen.x() + screen.width() - self._chat_w))
        py = pet_rect.y() + pet_rect.height() + CHAT_MARGIN
        if py + h > screen.y() + screen.height():
            py = pet_rect.y() - h - CHAT_MARGIN
        self.move(px, py)

    def toggle(self, pet_rect):
        if self.isVisible():
            self._animate_close()
        else:
            self._ensure_loaded()
            self.reposition(pet_rect)
            self._animate_open()

    def _animate_open(self):
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        anim = QPropertyAnimation(self, b"windowOpacity", self)
        anim.setDuration(200)
        anim.setStartValue(0.0)
        anim.setEndValue(0.92)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.start()
        self._open_anim = anim

    def _animate_close(self):
        anim = QPropertyAnimation(self, b"windowOpacity", self)
        anim.setDuration(150)
        anim.setStartValue(0.92)
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.Type.InCubic)
        anim.finished.connect(self.hide)
        anim.start()
        self._close_anim = anim
