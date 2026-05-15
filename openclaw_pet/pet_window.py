"""PyQt6 desktop pet window for OpenClaw."""

from __future__ import annotations

import json
import signal
import sys
import webbrowser
from pathlib import Path

from PyQt6.QtCore import QEvent, QObject, QPoint, Qt, QThread, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import (
    QApplication,
    QMenu,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from .activity_watcher import ActivityWatcher
from .chat_panel import ChatPanel
from .config import get_api_url, get_token, load_prefs, save_prefs, DEFAULTS
from .logging_setup import get_logger
from .status_poller import StatusPoller

logger = get_logger("window")

_HERE = Path(__file__).parent
_HTML_PATH = _HERE / "pet.html"
_ASSETS_DIR = _HERE / "assets"

SIZES = {"S": 80, "M": 100, "L": 130}
DEFAULT_SIZE = "M"


class _PetPage(QWebEnginePage):
    def __init__(self, profile: QWebEngineProfile, parent=None):
        super().__init__(profile, parent)

    def javaScriptConsoleMessage(self, level, message, line, source):
        pass


class PetWindow(QWidget):
    def __init__(self):
        super().__init__()
        self._api_url = get_api_url()
        self._token = get_token()
        self._drag_pos: QPoint | None = None
        self._press_pos: QPoint = QPoint(0, 0)
        self._has_dragged = False
        self._prev_state = "idle"
        self._chat_panel: ChatPanel | None = None

        prefs = load_prefs()
        self._size_key = prefs.get("size", DEFAULT_SIZE)
        pet_size = SIZES.get(self._size_key, SIZES[DEFAULT_SIZE])
        self._pet_size = pet_size
        self._padding_top = 30  # space for speech bubble above pet

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setFixedSize(pet_size, pet_size + self._padding_top)

        screen = QApplication.primaryScreen().availableGeometry()
        saved_x = prefs.get("x")
        saved_y = prefs.get("y")
        if saved_x is not None and saved_y is not None:
            self.move(int(saved_x), int(saved_y))
        else:
            self.move(screen.width() - pet_size - 40, screen.height() - pet_size - 20)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._web = QWebEngineView(self)
        self._profile = QWebEngineProfile(self)
        page = _PetPage(self._profile, self._web)
        page.setBackgroundColor(QColor(0, 0, 0, 0))
        self._web.setPage(page)
        self._web.setStyleSheet("background: transparent; border: none;")
        self._web.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        layout.addWidget(self._web)

        self._web.installEventFilter(self)
        self._web.loadFinished.connect(self._install_child_event_filter)

        html_content = _HTML_PATH.read_text(encoding="utf-8")
        base_url = QUrl.fromLocalFile(str(_ASSETS_DIR) + "/")
        self._web.setHtml(html_content, base_url)

        self._chat_panel = ChatPanel(self._api_url, self._token, profile=self._profile)

        self._poll_thread = QThread(self)
        self._poller = StatusPoller(self._api_url, self._token)
        self._poller.moveToThread(self._poll_thread)
        self._poller.state_changed.connect(self._set_state)
        self._poll_timer = QTimer(self)
        self._poller.interval_changed.connect(self._poll_timer.setInterval)
        self._poll_timer.timeout.connect(self._poller.poll, Qt.ConnectionType.QueuedConnection)
        self._poll_thread.start()
        poll_ms = prefs.get("poll_interval_ms", DEFAULTS["poll_interval_ms"])
        self._poller.set_base_interval(poll_ms)
        self._poll_timer.start(poll_ms)

        self._setup_tray()

        self._activity_watcher = ActivityWatcher(self)
        self._activity_watcher.activity.connect(self._on_activity)
        self._activity_restore_timer = QTimer(self)
        self._activity_restore_timer.setSingleShot(True)
        self._activity_restore_timer.timeout.connect(
            lambda: self._set_state("idle") if self._prev_state == "thinking" else None
        )

    def _install_child_event_filter(self, ok: bool):
        for child in self._web.findChildren(QWidget):
            child.installEventFilter(self)
            child.setStyleSheet("background: transparent;")
            child.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        if ok:
            prefs = load_prefs()
            cfg = json.dumps({
                "autoSleepSeconds": prefs.get("auto_sleep_seconds", DEFAULTS["auto_sleep_seconds"]),
                "errorResetSeconds": prefs.get("error_reset_seconds", DEFAULTS["error_reset_seconds"]),
            })
            self._web.page().runJavaScript(f"petSetConfig({cfg});")

    def _setup_tray(self):
        self._tray = QSystemTrayIcon(self)
        self._tray.setToolTip("OpenClaw Pet")

        pixmap = QPixmap(64, 64)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor("#f8e8d4"))
        painter.setPen(QColor("#e0c9a8"))
        painter.drawEllipse(10, 8, 44, 48)
        painter.setBrush(QColor("#2d2d2d"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(22, 26, 6, 7)
        painter.drawEllipse(36, 26, 6, 7)
        painter.end()
        self._tray.setIcon(QIcon(pixmap))

        menu = QMenu()
        chat_action = QAction("Open chat", self)
        chat_action.triggered.connect(self._toggle_chat)
        menu.addAction(chat_action)

        web_action = QAction("Open WebUI", self)
        web_action.triggered.connect(lambda: webbrowser.open(self._api_url))
        menu.addAction(web_action)

        settings_action = QAction("Settings...", self)
        settings_action.triggered.connect(self._open_settings)
        menu.addAction(settings_action)

        menu.addSeparator()
        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(QApplication.instance().quit)
        menu.addAction(quit_action)

        self._tray.setContextMenu(menu)
        self._tray.activated.connect(self._on_tray_activated)
        self._tray.show()

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._toggle_chat()

    def _toggle_chat(self):
        if self._chat_panel:
            self._chat_panel.toggle(self.geometry())

    def _set_state(self, state: str):
        if state == self._prev_state:
            return
        if self._prev_state == "error" and state == "idle":
            self._web.page().runJavaScript('petToast("connected", "success");')
        elif state == "error" and self._prev_state != "error":
            self._web.page().runJavaScript('petToast("offline", "error");')
        self._prev_state = state
        self._web.page().runJavaScript(f"petUpdateState({json.dumps(state)});")

    def _on_activity(self, kind: str):
        if kind == "user_message":
            self._web.page().runJavaScript("petUpdateState('thinking');")
            self._prev_state = "thinking"
            self._activity_restore_timer.start(3000)
        elif kind == "assistant_message":
            self._activity_restore_timer.stop()
            self._web.page().runJavaScript("petPoke();")
            self._web.page().runJavaScript('petToast("meow~", "info");')
            if self._prev_state == "thinking":
                self._prev_state = "idle"
                self._web.page().runJavaScript("petUpdateState('idle');")

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.HoverEnter:
            self._web.page().runJavaScript("petHoverTilt();")
            return False

        if event.type() == QEvent.Type.MouseButtonPress:
            if event.button() == Qt.MouseButton.LeftButton:
                self._press_pos = event.globalPosition().toPoint()
                self._drag_pos = self._press_pos - self.frameGeometry().topLeft()
                self._has_dragged = False
                return True
            if event.button() == Qt.MouseButton.RightButton:
                if hasattr(self, "_tray"):
                    self._tray.contextMenu().popup(event.globalPosition().toPoint())
                return True

        if event.type() == QEvent.Type.MouseMove and self._drag_pos is not None:
            pos = event.globalPosition().toPoint()
            if (pos - self._press_pos).manhattanLength() > 4:
                self._has_dragged = True
            self.move(pos - self._drag_pos)
            if self._chat_panel and self._chat_panel.isVisible():
                self._chat_panel.reposition(self.geometry())
            return True

        if event.type() == QEvent.Type.MouseButtonRelease:
            if event.button() == Qt.MouseButton.LeftButton:
                self._drag_pos = None
                if self._has_dragged:
                    self._web.page().runJavaScript("petWobble();")
                else:
                    self._toggle_chat()
                    self._web.page().runJavaScript("petPoke();")
                self._save_prefs()
                return True

        return super().eventFilter(obj, event)

    def closeEvent(self, event):
        self._save_prefs()
        self._poller.stop()
        self._poll_thread.quit()
        self._poll_thread.wait(1000)
        if self._chat_panel:
            self._chat_panel.close()
        event.accept()

    def _save_prefs(self):
        prefs = load_prefs()
        prefs.update({"x": self.x(), "y": self.y(), "size": self._size_key})
        save_prefs(prefs)

    def _open_settings(self):
        from .settings_dialog import SettingsDialog
        dlg = SettingsDialog(load_prefs(), self)
        if dlg.exec():
            self._apply_settings(dlg.result_prefs())

    def _apply_settings(self, new_prefs: dict):
        prefs = load_prefs()
        prefs.update(new_prefs)
        save_prefs(prefs)

        new_size_key = prefs.get("size", DEFAULT_SIZE)
        if new_size_key != self._size_key:
            self._size_key = new_size_key
            pet_size = SIZES.get(self._size_key, SIZES[DEFAULT_SIZE])
            self.setFixedSize(pet_size, pet_size + self._padding_top)

        poll_ms = prefs.get("poll_interval_ms", DEFAULTS["poll_interval_ms"])
        self._poller.set_base_interval(poll_ms)
        self._poll_timer.setInterval(poll_ms)

        cfg = json.dumps({
            "autoSleepSeconds": prefs.get("auto_sleep_seconds", DEFAULTS["auto_sleep_seconds"]),
            "errorResetSeconds": prefs.get("error_reset_seconds", DEFAULTS["error_reset_seconds"]),
        })
        self._web.page().runJavaScript(f"petSetConfig({cfg});")

        theme = prefs.get("chat_theme", "")
        if self._chat_panel:
            self._chat_panel.set_theme(theme)
