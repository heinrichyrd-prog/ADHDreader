from __future__ import annotations

import json
import logging
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QThread, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QComboBox,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWizard,
    QWizardPage,
)

from adv_reader.reader.import_pipeline import ImportPipeline
from adv_reader.reader.llm_client import LLMError


class ImportWizard(QWizard):
    def __init__(self, root: Path, pipeline: ImportPipeline, parent=None) -> None:
        super().__init__(parent)
        self.root = root
        self.pipeline = pipeline
        self.source_path: Path | None = None
        self.parsed_book = None
        self.script = None
        self.setWindowTitle("导入书籍")
        self.file_page = FilePage(self)
        self.preview_page = PreviewPage(self)
        self.scenario_page = ScenarioPage(self)
        self.llm_page = LLMPage(self)
        self.generate_page = GeneratePage(self)
        self.script_preview_page = ScriptPreviewPage(self)
        for page in (
            self.file_page,
            self.preview_page,
            self.scenario_page,
            self.llm_page,
            self.generate_page,
            self.script_preview_page,
        ):
            self.addPage(page)


class FilePage(QWizardPage):
    def __init__(self, wizard: ImportWizard) -> None:
        super().__init__(wizard)
        self.wizard_ref = wizard
        self.setTitle("选择文件")
        self.path_label = QLabel("未选择文件")
        button = QPushButton("选择 .txt / .epub / .mobi")
        button.clicked.connect(self.choose_file)
        layout = QVBoxLayout(self)
        layout.addWidget(self.path_label)
        layout.addWidget(button)

    def choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "选择电子书", str(self.wizard_ref.root), "Books (*.txt *.epub *.mobi)"
        )
        if path:
            self.wizard_ref.source_path = Path(path)
            self.path_label.setText(path)
            self.completeChanged.emit()

    def isComplete(self) -> bool:
        return self.wizard_ref.source_path is not None


class PreviewPage(QWizardPage):
    def __init__(self, wizard: ImportWizard) -> None:
        super().__init__(wizard)
        self.wizard_ref = wizard
        self.setTitle("解析结果预览")
        self.preview = QTextEdit()
        self.preview.setReadOnly(True)
        layout = QVBoxLayout(self)
        layout.addWidget(self.preview)

    def initializePage(self) -> None:
        try:
            self.wizard_ref.parsed_book = self.wizard_ref.pipeline.parse(
                self.wizard_ref.source_path
            )
            preview = self.wizard_ref.pipeline.preview(self.wizard_ref.parsed_book)
            self.preview.setText(json.dumps(preview, ensure_ascii=False, indent=2))
        except Exception as exc:
            logging.exception("解析失败")
            QMessageBox.critical(self, "解析失败", str(exc))


class ScenarioPage(QWizardPage):
    def __init__(self, wizard: ImportWizard) -> None:
        super().__init__(wizard)
        self.wizard_ref = wizard
        self.setTitle("选择阅读情境")
        self.combo = QComboBox()
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("请选择一种 ADV 包装情境："))
        layout.addWidget(self.combo)

    def initializePage(self) -> None:
        self.combo.clear()
        for scenario in self.wizard_ref.pipeline.registry.scenarios():
            self.combo.addItem(f"{scenario['name']} ({scenario['id']})", scenario["id"])

    def selected_scenario(self) -> str:
        return str(self.combo.currentData())


class LLMPage(QWizardPage):
    def __init__(self, wizard: ImportWizard) -> None:
        super().__init__(wizard)
        self.wizard_ref = wizard
        self.setTitle("配置 LLM")
        self.label = QLabel()
        self.label.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addWidget(self.label)

    def initializePage(self) -> None:
        path = self.wizard_ref.root / "config" / "llm_config.json"
        example_path = self.wizard_ref.root / "config" / "llm_config.example.json"
        if not path.exists():
            self.label.setText(
                f"生成完整 ADV 剧本需要配置 OpenAI-compatible API。\n\n"
                f"⚠ 未找到配置文件：{path}\n\n"
                f"请先关闭向导，点击主窗口的「设置」按钮配置 LLM API Key。\n"
                f"也可以手动复制 {example_path.name} 到 {path.name} 并填入 api_key。"
            )
        else:
            self.label.setText(
                f"生成完整 ADV 剧本需要配置 OpenAI-compatible API。\n"
                f"当前配置文件：{path}\n"
                "如果 api_key 为空，请关闭向导，返回主窗口单击「设置」填入 Key 后再导入。"
            )


# ── background worker for LLM generation ─────────────────────────

class _GenerationWorker(QObject):
    """Runs pipeline.generate_script() in a background thread."""
    progress = Signal(int, int, str)   # current, total, message
    finished = Signal(object)          # script dict or None
    error = Signal(str)                # error message

    def __init__(
        self,
        pipeline: ImportPipeline,
        parsed_book,
        scenario_id: str,
        config_path: Path,
    ) -> None:
        super().__init__()
        self.pipeline = pipeline
        self.parsed_book = parsed_book
        self.scenario_id = scenario_id
        self.config_path = config_path
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        try:
            script = self.pipeline.generate_script(
                self.parsed_book,
                self.scenario_id,
                self.config_path,
                progress_callback=self._on_progress,
                cancel_flag=lambda: self._cancelled,
            )
            self.finished.emit(script)
        except Exception as exc:
            self.error.emit(str(exc))

    def _on_progress(self, current: int, total: int, message: str) -> None:
        self.progress.emit(current, total, message)


# ── GeneratePage (threaded) ──────────────────────────────────────

class GeneratePage(QWizardPage):
    def __init__(self, wizard: ImportWizard) -> None:
        super().__init__(wizard)
        self.wizard_ref = wizard
        self._thread: QThread | None = None
        self._worker: _GenerationWorker | None = None
        self._generation_done = False
        self._generation_ok = False

        self.setTitle("生成剧本")
        self.setSubTitle("LLM 将在后台生成 reading_script.json，UI 不会冻结。")

        self.status = QLabel("点击下方按钮开始生成。")
        self.status.setWordWrap(True)
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)

        self.start_button = QPushButton("开始生成")
        self.cancel_button = QPushButton("取消")
        self.cancel_button.setEnabled(False)
        self.start_button.clicked.connect(self.start_generation)
        self.cancel_button.clicked.connect(self.cancel_generation)

        layout = QVBoxLayout(self)
        layout.addWidget(self.status)
        layout.addWidget(self.progress_bar)
        layout.addWidget(self.start_button)
        layout.addWidget(self.cancel_button)
        layout.addStretch(1)

    def isComplete(self) -> bool:
        return self._generation_done and self._generation_ok

    def initializePage(self) -> None:
        self._generation_done = False
        self._generation_ok = False
        self.progress_bar.setVisible(False)
        self.start_button.setEnabled(True)
        self.cancel_button.setEnabled(False)
        self.status.setText("点击下方按钮开始生成。")
        self.completeChanged.emit()

    def start_generation(self) -> None:
        scenario_id = self.wizard_ref.scenario_page.selected_scenario()
        config_path = self.wizard_ref.root / "config" / "llm_config.json"

        # Validate config before starting
        from adv_reader.reader.llm_client import LLMConfig
        try:
            LLMConfig.load(config_path).validate_for_generation()
        except LLMError as exc:
            QMessageBox.warning(self, "LLM 配置问题", str(exc))
            return

        self.start_button.setEnabled(False)
        self.cancel_button.setEnabled(True)
        self.progress_bar.setVisible(True)
        self.progress_bar.setMaximum(0)  # indeterminate while waiting
        self.status.setText("正在启动 LLM 请求...")
        self.completeChanged.emit()

        self._thread = QThread(self)
        self._worker = _GenerationWorker(
            self.wizard_ref.pipeline,
            self.wizard_ref.parsed_book,
            scenario_id,
            config_path,
        )
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished.connect(self._on_finished)
        self._worker.error.connect(self._on_error)
        self._worker.finished.connect(self._thread.quit)
        self._worker.error.connect(self._thread.quit)
        self._thread.finished.connect(self._thread.deleteLater)
        self._thread.start()

    def cancel_generation(self) -> None:
        if self._worker:
            self._worker.cancel()
            self.status.setText("正在取消...")
            self.cancel_button.setEnabled(False)

    def _on_progress(self, current: int, total: int, message: str) -> None:
        self.status.setText(message)
        if total > 0 and current > 0:
            self.progress_bar.setMaximum(total)
            self.progress_bar.setValue(current)

    def _on_finished(self, script) -> None:
        self.wizard_ref.script = script
        self._generation_done = True
        self._generation_ok = script is not None
        self.start_button.setEnabled(False)
        self.cancel_button.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setMaximum(1)
        self.progress_bar.setValue(1)

        if script:
            metadata = script.get("metadata", {})
            self.status.setText(
                f"剧本生成完成！\n"
                f"章节：{len(script.get('chapters', []))} 章\n"
                f"原文句数：{metadata.get('original_sentence_count', 0)}\n"
                f"LLM 插入节点：{metadata.get('llm_generated_node_count', 0)}\n"
                f"原文占比：{metadata.get('original_text_ratio', 0):.2%}"
            )
        self.completeChanged.emit()

    def _on_error(self, message: str) -> None:
        self._generation_done = True
        self._generation_ok = False
        self.start_button.setEnabled(True)
        self.cancel_button.setEnabled(False)
        self.progress_bar.setVisible(False)
        self.status.setText(f"生成失败：{message}")
        QMessageBox.warning(self, "生成失败", message)
        self.completeChanged.emit()


class ScriptPreviewPage(QWizardPage):
    def __init__(self, wizard: ImportWizard) -> None:
        super().__init__(wizard)
        self.wizard_ref = wizard
        self.setTitle("剧本预览与开始阅读")
        self.preview = QTextEdit()
        self.preview.setReadOnly(False)
        self.preview.setAlignment(Qt.AlignLeft)
        save_button = QPushButton("保存剧本修改")
        save_button.clicked.connect(self.save_script_edits)
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel("可以在这里修改顶层 scenario，以及每章 default_background / default_character。")
        )
        layout.addWidget(self.preview)
        layout.addWidget(save_button)

    def initializePage(self) -> None:
        script = self.wizard_ref.script
        if not script:
            self.preview.setText("尚未生成剧本。请检查 LLM 配置后重新生成。")
            return
        self.preview.setText(json.dumps(script, ensure_ascii=False, indent=2))

    def save_script_edits(self) -> None:
        try:
            script = json.loads(self.preview.toPlainText())
        except json.JSONDecodeError as exc:
            QMessageBox.warning(self, "JSON 格式错误", str(exc))
            return
        self.wizard_ref.script = script
        script_path = (
            self.wizard_ref.root
            / "data"
            / "scripts"
            / script["book_id"]
            / "reading_script.json"
        )
        script_path.parent.mkdir(parents=True, exist_ok=True)
        script_path.write_text(
            json.dumps(script, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        QMessageBox.information(self, "已保存", f"已保存到 {script_path}")
