from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QPoint, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from adv_reader.reader.database import AppDatabase
from adv_reader.reader.import_pipeline import ImportPipeline
from adv_reader.ui.adv_player import AdvPlayer
from adv_reader.ui.import_wizard import ImportWizard
from adv_reader.ui.settings_dialog import SettingsDialog


class MainWindow(QMainWindow):
    def __init__(self, root: Path) -> None:
        super().__init__()
        self.root = root
        self.setWindowTitle("ADV 阅读器 MVP")
        self.resize(1200, 760)
        self.pipeline = ImportPipeline(root)
        self.database = AppDatabase(root / "data" / "database.sqlite")
        self.database.initialize()
        self.ensure_sample_book()
        self.player = AdvPlayer(root, self.database)
        self.player.set_settings_callback(self.open_settings)
        self.book_list = QListWidget()
        self.book_list.itemDoubleClicked.connect(self.open_selected_book)
        self.book_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.book_list.customContextMenuRequested.connect(self._on_book_context_menu)

        import_button = QPushButton("导入书籍")
        regenerate_button = QPushButton("重新生成剧本")
        open_script_button = QPushButton("打开 reading_script.json")
        settings_button = QPushButton("设置")
        refresh_button = QPushButton("刷新")

        import_button.clicked.connect(self.open_import_wizard)
        regenerate_button.clicked.connect(self.regenerate_current_book)
        open_script_button.clicked.connect(self.open_script_file)
        settings_button.clicked.connect(self.open_settings)
        refresh_button.clicked.connect(self.refresh_books)

        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar_layout = QVBoxLayout(sidebar)
        title = QLabel("书库")
        title.setObjectName("TitleLabel")
        sidebar_layout.addWidget(title)
        sidebar_layout.addWidget(self.book_list)
        sidebar_layout.addWidget(import_button)
        sidebar_layout.addWidget(regenerate_button)
        sidebar_layout.addWidget(open_script_button)
        sidebar_layout.addWidget(settings_button)
        sidebar_layout.addWidget(refresh_button)

        splitter = QSplitter()
        splitter.addWidget(sidebar)
        splitter.addWidget(self.player)
        splitter.setSizes([280, 920])

        root_widget = QWidget()
        layout = QHBoxLayout(root_widget)
        layout.addWidget(splitter)
        self.setCentralWidget(root_widget)
        self.refresh_books()

    def ensure_sample_book(self) -> None:
        sample_script = self.root / "data" / "scripts" / "sample_book" / "reading_script.json"
        if not sample_script.exists():
            return
        script = json.loads(sample_script.read_text(encoding="utf-8"))
        metadata = script.get("metadata", {})
        self.database.upsert_book(
            {
                "id": script["book_id"],
                "title": script["title"],
                "source_path": str(self.root / "samples" / "sample_book.txt"),
                "source_type": "txt",
                "scenario": script["scenario"],
                "script_path": str(sample_script),
                "original_sentence_count": metadata.get("original_sentence_count", 0),
                "llm_generated_node_count": metadata.get("llm_generated_node_count", 0),
                "original_text_ratio": metadata.get("original_text_ratio", 0),
            }
        )

    def refresh_books(self) -> None:
        self.book_list.clear()
        for book in self.database.list_books():
            ratio_text = f"| 原文占比 {book['original_text_ratio']:.2f}" if book.get("original_text_ratio") else ""
            self.book_list.addItem(f"{book['title']} | {book['scenario']}{ratio_text} | {book['id']}")

    def open_import_wizard(self) -> None:
        wizard = ImportWizard(self.root, self.pipeline, self)
        if wizard.exec():
            self.refresh_books()
            if wizard.script:
                script_path = self.root / "data" / "scripts" / wizard.script["book_id"] / "reading_script.json"
                self.player.load_script(script_path)

    def regenerate_current_book(self) -> None:
        selected = self._selected_book_id()
        if not selected:
            QMessageBox.information(self, "提示", "请先在书库中选择一本书。")
            return

        config_path = self.root / "config" / "llm_config.json"
        if not config_path.exists():
            QMessageBox.warning(
                self,
                "缺少 LLM 配置",
                f"未找到 {config_path}。请先在设置中配置 LLM API Key。\n"
                f"可以复制 config/llm_config.example.json 到 config/llm_config.json 并填入 api_key。",
            )
            return

        reply = QMessageBox.question(
            self,
            "重新生成剧本",
            "将调用 LLM 重新生成 reading_script.json。之前的剧本会被覆盖，是否继续？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        try:
            script = self.pipeline.regenerate_script(selected, config_path)
            QMessageBox.information(
                self,
                "完成",
                f"剧本已重新生成。\n原文句数：{script['metadata']['original_sentence_count']}\n"
                f"LLM 插入节点：{script['metadata']['llm_generated_node_count']}\n"
                f"原文占比：{script['metadata']['original_text_ratio']:.2%}",
            )
            self.refresh_books()
            script_path = self.root / "data" / "scripts" / script["book_id"] / "reading_script.json"
            self.player.load_script(script_path)
        except Exception as exc:
            logging.exception("重新生成剧本失败")
            QMessageBox.critical(self, "重新生成失败", str(exc))

    def _selected_book_id(self) -> str | None:
        item = self.book_list.currentItem()
        if item is None:
            return None
        return item.text().split("|")[-1].strip()

    def open_selected_book(self) -> None:
        book_id = self._selected_book_id()
        if not book_id:
            return
        book = self.database.get_book(book_id)
        if not book:
            return
        self.player.load_script(Path(book["script_path"]))

    def open_script_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "打开 reading_script.json",
            str(self.root / "data"),
            "JSON (*.json)",
        )
        if path:
            self.player.load_script(Path(path))

    def open_settings(self) -> None:
        dialog = SettingsDialog(self.root / "config" / "llm_config.json", self)
        dialog.exec()

    # ─── context menu / save & load ────────────────────────────

    def _on_book_context_menu(self, pos: QPoint) -> None:
        item = self.book_list.itemAt(pos)
        if item is None:
            return
        book_id = item.text().split("|")[-1].strip()
        menu = QMenu(self)
        save_action = QAction("存档", menu)
        load_action = QAction("读档", menu)
        save_action.triggered.connect(lambda: self._save_dialog(book_id))
        load_action.triggered.connect(lambda: self._load_dialog(book_id))
        menu.addAction(save_action)
        menu.addAction(load_action)
        menu.exec(self.book_list.mapToGlobal(pos))

    def _save_dialog(self, book_id: str) -> None:
        position = self.player.current_position()
        if not position:
            QMessageBox.information(self, "提示", "请先打开一本书并阅读到某个位置。")
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("存档 — 选择槽位")
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel(f"当前：{position['chapter_title']} — {position.get('node_text', '')}"))

        existing_slots = self.database.list_slots(book_id)
        slot_map = {s["slot_number"]: s for s in existing_slots}

        grid = QGridLayout()
        for i in range(1, 11):
            btn = QPushButton()
            btn.setMinimumHeight(48)
            if i in slot_map:
                s = slot_map[i]
                btn.setText(f"槽位 {i}\n{s['chapter_id']} #{s['node_index']}")
            else:
                btn.setText(f"槽位 {i}\n(空)")
            btn.clicked.connect(lambda checked, n=i: self._do_save(book_id, n, dialog))
            row, col = (i - 1) // 5, (i - 1) % 5
            grid.addWidget(btn, row, col)
        layout.addLayout(grid)
        dialog.exec()

    def _do_save(self, book_id: str, slot_number: int, dialog: QDialog) -> None:
        position = self.player.current_position()
        if not position:
            return
        self.database.save_slot(
            book_id, slot_number,
            position["chapter_id"], position["node_index"],
            label=position.get("chapter_title", ""),
        )
        dialog.accept()
        QMessageBox.information(self, "存档", f"已保存到槽位 {slot_number}。")

    def _load_dialog(self, book_id: str) -> None:
        existing_slots = self.database.list_slots(book_id)
        if not existing_slots:
            QMessageBox.information(self, "读档", "该书没有存档记录。")
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("读档 — 选择槽位")
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("选择一个存档加载："))

        grid = QGridLayout()
        for i in range(1, 11):
            btn = QPushButton()
            btn.setMinimumHeight(48)
            slot = next((s for s in existing_slots if s["slot_number"] == i), None)
            if slot:
                btn.setText(f"槽位 {i}\n{slot['chapter_id']} #{slot['node_index']}")
                btn.clicked.connect(lambda checked, s=slot, d=dialog: self._do_load(s, d))
            else:
                btn.setText(f"槽位 {i}\n(空)")
                btn.setEnabled(False)
            row, col = (i - 1) // 5, (i - 1) % 5
            grid.addWidget(btn, row, col)
        layout.addLayout(grid)
        dialog.exec()

    def _do_load(self, slot: dict, dialog: QDialog) -> None:
        dialog.accept()
        book = self.database.get_book(slot["book_id"])
        if not book:
            QMessageBox.warning(self, "错误", "找不到对应的书籍记录。")
            return
        script_path = Path(book["script_path"])
        if not script_path.exists():
            QMessageBox.warning(self, "错误", f"剧本文件不存在：{script_path}")
            return
        self.player.load_script(script_path, start_node_index=slot["node_index"])


def run() -> None:
    root = Path(__file__).resolve().parents[2]
    log_path = root / "data" / "app.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=log_path,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        encoding="utf-8",
    )
    app = QApplication(sys.argv)
    qss = root / "adv_reader" / "ui" / "styles.qss"
    if qss.exists():
        app.setStyleSheet(qss.read_text(encoding="utf-8"))
    window = MainWindow(root)
    window.show()
    try:
        sys.exit(app.exec())
    except Exception as exc:
        logging.exception("应用运行失败")
        QMessageBox.critical(None, "应用运行失败", str(exc))
