"""Settings dialog for OpenClaw Desktop Pet."""

from __future__ import annotations

from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .config import DEFAULTS


class SettingsDialog(QDialog):
    def __init__(self, prefs: dict[str, Any], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setFixedWidth(280)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self._size_combo = QComboBox()
        self._size_combo.addItems(["S", "M", "L"])
        self._size_combo.setCurrentText(prefs.get("size", DEFAULTS["size"]))
        form.addRow("Pet size:", self._size_combo)

        self._poll_spin = QSpinBox()
        self._poll_spin.setRange(1, 30)
        self._poll_spin.setSuffix(" s")
        self._poll_spin.setValue(prefs.get("poll_interval_ms", DEFAULTS["poll_interval_ms"]) // 1000)
        form.addRow("Poll interval:", self._poll_spin)

        self._history_spin = QSpinBox()
        self._history_spin.setRange(10, 200)
        self._history_spin.setValue(prefs.get("chat_history_limit", DEFAULTS["chat_history_limit"]))
        form.addRow("Chat history:", self._history_spin)

        self._sleep_spin = QSpinBox()
        self._sleep_spin.setRange(30, 600)
        self._sleep_spin.setSuffix(" s")
        self._sleep_spin.setValue(prefs.get("auto_sleep_seconds", DEFAULTS["auto_sleep_seconds"]))
        form.addRow("Auto-sleep after:", self._sleep_spin)

        self._theme_combo = QComboBox()
        themes = [
            ("Default", ""),
            ("Starry Purple", "purple"),
            ("Deep Ocean", "ocean"),
            ("Forest", "forest"),
            ("Glass", "glass"),
            ("Grid", "mesh"),
            ("Dots", "dots"),
        ]
        self._theme_keys = [t[1] for t in themes]
        for label, _ in themes:
            self._theme_combo.addItem(label)
        current = prefs.get("chat_theme", DEFAULTS["chat_theme"])
        if current in self._theme_keys:
            self._theme_combo.setCurrentIndex(self._theme_keys.index(current))
        form.addRow("Chat theme:", self._theme_combo)

        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def result_prefs(self) -> dict[str, Any]:
        return {
            "size": self._size_combo.currentText(),
            "poll_interval_ms": self._poll_spin.value() * 1000,
            "chat_history_limit": self._history_spin.value(),
            "auto_sleep_seconds": self._sleep_spin.value(),
            "chat_theme": self._theme_keys[self._theme_combo.currentIndex()],
        }
