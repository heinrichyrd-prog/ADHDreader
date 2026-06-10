from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QDoubleSpinBox,
    QVBoxLayout,
)


class SettingsDialog(QDialog):
    def __init__(self, config_path: Path, parent=None) -> None:
        super().__init__(parent)
        self.config_path = config_path
        self.setWindowTitle("LLM 设置")
        self.base_url = QLineEdit()
        self.api_key = QLineEdit()
        self.api_key.setEchoMode(QLineEdit.Password)
        self.model = QLineEdit()
        self.temperature = QDoubleSpinBox()
        self.temperature.setRange(0, 2)
        self.temperature.setSingleStep(0.1)
        self.max_tokens = QSpinBox()
        self.max_tokens.setRange(256, 128000)
        self.timeout = QSpinBox()
        self.timeout.setRange(5, 600)
        self.enable_llm = QCheckBox("启用 LLM")

        form = QFormLayout()
        form.addRow("base_url", self.base_url)
        form.addRow("api_key", self.api_key)
        form.addRow("model", self.model)
        form.addRow("temperature", self.temperature)
        form.addRow("max_tokens", self.max_tokens)
        form.addRow("timeout", self.timeout)
        form.addRow("", self.enable_llm)

        save_button = QPushButton("保存")
        cancel_button = QPushButton("取消")
        save_button.clicked.connect(self.save)
        cancel_button.clicked.connect(self.reject)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(save_button)
        buttons.addWidget(cancel_button)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addLayout(buttons)
        self.load()

    def load(self) -> None:
        if self.config_path.exists():
            payload = json.loads(self.config_path.read_text(encoding="utf-8"))
        else:
            example = self.config_path.with_name("llm_config.example.json")
            payload = json.loads(example.read_text(encoding="utf-8")) if example.exists() else {}
        self.base_url.setText(payload.get("base_url", "https://api.openai.com/v1"))
        self.api_key.setText(payload.get("api_key", ""))
        self.model.setText(payload.get("model", "gpt-4.1-mini"))
        self.temperature.setValue(float(payload.get("temperature", 0.4)))
        self.max_tokens.setValue(int(payload.get("max_tokens", 6000)))
        self.timeout.setValue(int(payload.get("timeout", 120)))
        self.enable_llm.setChecked(bool(payload.get("enable_llm", True)))

    def save(self) -> None:
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "base_url": self.base_url.text().strip(),
            "api_key": self.api_key.text().strip(),
            "model": self.model.text().strip(),
            "temperature": self.temperature.value(),
            "max_tokens": self.max_tokens.value(),
            "timeout": self.timeout.value(),
            "enable_llm": self.enable_llm.isChecked(),
        }
        self.config_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        self.accept()
