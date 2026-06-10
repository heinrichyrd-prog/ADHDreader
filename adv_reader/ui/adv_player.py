from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Qt, QPropertyAnimation, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QKeyEvent, QMouseEvent, QPixmap, QWheelEvent
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from adv_reader.reader.asset_registry import AssetRegistry
from adv_reader.reader.database import AppDatabase
from adv_reader.reader.llm_client import LLMConfig, OpenAICompatibleClient

FADE_DURATION_MS = 350
SPRITE_HEIGHT = 720


# ── background worker for character-voice chat ─────────────────────

class _ChatWorker(QObject):
    finished = Signal(str)   # response text
    error = Signal(str)      # error message

    def __init__(self, config_path: Path, messages: list[dict[str, str]]) -> None:
        super().__init__()
        self.config_path = config_path
        self.messages = messages

    def run(self) -> None:
        try:
            config = LLMConfig.load(self.config_path)
            config.validate_for_generation()
            client = OpenAICompatibleClient(config)
            response = client.chat(self.messages)
            self.finished.emit(response)
        except Exception as exc:
            self.error.emit(str(exc))


class AdvPlayer(QWidget):
    def __init__(self, root: Path, database: AppDatabase, parent=None) -> None:
        super().__init__(parent)
        self.root = root
        self.database = database
        self.registry = AssetRegistry(root)
        self.script: dict[str, Any] | None = None
        self.flat_nodes: list[tuple[str, dict[str, Any]]] = []
        self.node_index = 0
        self.visible_chars = 0
        self._settings_callback = None  # set by MainWindow
        self._chapter_files: list[dict[str, Any]] = []
        self._preload_index = 0
        self._index_dir: Path | None = None

        # --- background with fade ---
        self.background = QLabel()
        self.background.setAlignment(Qt.AlignCenter)
        self.background.setScaledContents(True)
        self.bg_opacity = QGraphicsOpacityEffect(self.background)
        self.background.setGraphicsEffect(self.bg_opacity)

        # --- character with fade ---
        self.character = QLabel()
        self.character.setAlignment(Qt.AlignBottom | Qt.AlignHCenter)
        self.char_opacity = QGraphicsOpacityEffect(self.character)
        self.character.setGraphicsEffect(self.char_opacity)

        # --- info labels ---
        self.chapter_label = QLabel("未加载")
        self.chapter_label.setObjectName("ChapterLabel")
        self.mood_label = QLabel("")
        self.mood_label.setObjectName("MoodLabel")
        self.progress_label = QLabel("0 / 0")
        self.ratio_label = QLabel("")
        self.speaker_label = QLabel("")
        self.speaker_label.setObjectName("SpeakerLabel")
        self.text_label = QLabel("")
        self.text_label.setObjectName("TextLabel")
        self.text_label.setWordWrap(True)
        self.text_label.setMinimumHeight(120)

        self.chapter_jump_btn = QPushButton("章节 ▾")
        self.chapter_jump_btn.setObjectName("ChapterJumpBtn")
        self.chapter_jump_btn.clicked.connect(self._show_chapter_menu)

        self.timer = QTimer(self)
        self.timer.setInterval(28)
        self.timer.timeout.connect(self.tick_typewriter)

        prev_button = QPushButton("上一句")
        next_button = QPushButton("下一句")
        back_button = QPushButton("回退三句")
        favorite_button = QPushButton("收藏")
        settings_button = QPushButton("设置")
        prev_button.clicked.connect(self.previous_node)
        next_button.clicked.connect(self.next_or_skip)
        back_button.clicked.connect(lambda: self.jump_relative(-3))
        favorite_button.clicked.connect(self.favorite_current)
        settings_button.clicked.connect(self._open_settings)

        # --- chapter info panel (collapsible, right side) ---
        self.chapter_info_btn = QPushButton("章节信息")
        self.chapter_info_btn.setObjectName("ChapterInfoBtn")
        self.chapter_info_btn.clicked.connect(self._toggle_chapter_info)

        self.chapter_info_panel = QFrame()
        self.chapter_info_panel.setObjectName("ChapterInfoPanel")
        self.chapter_info_panel.setFixedWidth(260)
        self.chapter_info_panel.setVisible(False)
        info_layout = QVBoxLayout(self.chapter_info_panel)
        self.chapter_info_title = QLabel("")
        self.chapter_info_title.setObjectName("ChapterInfoTitle")
        self.chapter_info_title.setWordWrap(True)
        self.chapter_info_summary = QLabel("加载中...")
        self.chapter_info_summary.setObjectName("ChapterInfoSummary")
        self.chapter_info_summary.setWordWrap(True)
        self.chapter_info_summary.setAlignment(Qt.AlignTop)
        info_layout.addWidget(self.chapter_info_title)
        info_layout.addWidget(self.chapter_info_summary)
        info_layout.addStretch(1)

        # --- overlay: header, stretch, text area ---
        overlay_widget = QWidget()
        overlay_widget.setObjectName("Overlay")
        overlay = QVBoxLayout(overlay_widget)
        header_row = QHBoxLayout()
        header_row.addWidget(self.chapter_label)
        header_row.addWidget(self.chapter_jump_btn)
        header_row.addWidget(self.chapter_info_btn)
        header_row.addStretch(1)
        header_row.addWidget(self.mood_label)
        overlay.addLayout(header_row)
        overlay.addStretch(1)

        # Bottom area: text box + chapter info side by side
        bottom_row = QHBoxLayout()

        text_box = QFrame()
        text_box.setObjectName("TextBox")
        text_layout = QVBoxLayout(text_box)
        text_layout.addWidget(self.speaker_label)
        text_layout.addWidget(self.text_label)

        # --- chat area ---
        chat_frame = QFrame()
        chat_frame.setObjectName("ChatFrame")
        chat_layout = QVBoxLayout(chat_frame)
        chat_layout.setContentsMargins(0, 4, 0, 0)

        self.chat_response = QLabel("")
        self.chat_response.setObjectName("ChatResponse")
        self.chat_response.setWordWrap(True)
        self.chat_response.setVisible(False)
        self.chat_response.setMaximumHeight(120)

        chat_input_row = QHBoxLayout()
        self.chat_input = QLineEdit()
        self.chat_input.setObjectName("ChatInput")
        self.chat_input.setPlaceholderText("向当前角色提问...")
        self.chat_input.returnPressed.connect(self._send_chat)
        self.chat_send_btn = QPushButton("发送")
        self.chat_send_btn.setObjectName("ChatSendBtn")
        self.chat_send_btn.clicked.connect(self._send_chat)
        chat_input_row.addWidget(self.chat_input, 1)
        chat_input_row.addWidget(self.chat_send_btn)

        chat_layout.addWidget(self.chat_response)
        chat_layout.addLayout(chat_input_row)
        text_layout.addWidget(chat_frame)

        controls = QHBoxLayout()
        controls.addWidget(prev_button)
        controls.addWidget(next_button)
        controls.addWidget(back_button)
        controls.addWidget(favorite_button)
        controls.addWidget(settings_button)
        controls.addStretch(1)
        stats_row = QHBoxLayout()
        stats_row.addWidget(self.progress_label)
        stats_row.addStretch(1)
        stats_row.addWidget(self.ratio_label)
        controls.addLayout(stats_row)
        text_layout.addLayout(controls)

        bottom_row.addWidget(text_box, 1)
        bottom_row.addWidget(self.chapter_info_panel)
        overlay.addLayout(bottom_row)

        # Chat thread state
        self._chat_thread: QThread | None = None
        self._chat_worker: _ChatWorker | None = None

        root_layout = QGridLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.addWidget(self.background, 0, 0)
        root_layout.addWidget(self.character, 0, 0)
        root_layout.addWidget(overlay_widget, 0, 0)

    def set_settings_callback(self, callback) -> None:
        self._settings_callback = callback

    def _open_settings(self) -> None:
        if self._settings_callback:
            self._settings_callback()

    def load_script(self, script_path: Path, start_node_index: int | None = None) -> None:
        index_dir = script_path.parent
        index_path = index_dir / "index.json"

        if index_path.exists():
            self._load_from_index(index_path, index_dir)
        else:
            self._load_full_json(script_path)

        # Start background preload of remaining chapters
        QTimer.singleShot(50, self._preload_remaining)

        if start_node_index is not None:
            self.navigate_to_node(start_node_index)
        else:
            self.show_current_node()

    def _load_from_index(self, index_path: Path, index_dir: Path) -> None:
        """Fast path: load index.json + first chapter only."""
        self._index_dir = index_dir
        index = json.loads(index_path.read_text(encoding="utf-8"))
        self.script = {
            "book_id": index["book_id"],
            "title": index["title"],
            "scenario": index["scenario"],
            "original_text_ratio": index.get("original_text_ratio", 0),
            "metadata": index.get("metadata", {}),
            "chapters": [],
        }
        self.flat_nodes = []
        self._chapter_files = index.get("chapters", [])
        self._preload_index = 0

        # Load first chapter immediately
        if self._chapter_files:
            self._load_chapter_file(0, index_dir)

        # Restore progress: find node_index in flat_nodes
        progress = self.database.get_progress(self.script["book_id"])
        if progress:
            saved_node = progress.get("node_index", 0)
            self.node_index = min(saved_node, len(self.flat_nodes) - 1) if self.flat_nodes else 0
        else:
            self.node_index = 0

    def _load_chapter_file(self, chapter_index: int, index_dir: Path) -> None:
        """Load a single chapter file and append its nodes to flat_nodes."""
        if chapter_index >= len(self._chapter_files):
            return
        info = self._chapter_files[chapter_index]
        chapter_file = index_dir / info["file"]
        if chapter_file.exists():
            chapter = json.loads(chapter_file.read_text(encoding="utf-8"))
            self.script["chapters"].append(chapter)
            for node in chapter.get("nodes", []):
                self.flat_nodes.append((chapter["chapter_id"], node))
        self._preload_index = chapter_index + 1  # always advance, even on missing file

    def _preload_remaining(self) -> None:
        """Background preload: load one chapter per timer tick."""
        if not self._chapter_files or not self._index_dir:
            return
        if self._preload_index >= len(self._chapter_files):
            return
        self._load_chapter_file(self._preload_index, self._index_dir)
        if self._preload_index < len(self._chapter_files):
            QTimer.singleShot(10, self._preload_remaining)

    def _load_full_json(self, script_path: Path) -> None:
        """Legacy path: load entire reading_script.json at once."""
        self.script = json.loads(script_path.read_text(encoding="utf-8"))
        self._chapter_files = []
        self.flat_nodes = [
            (chapter["chapter_id"], node)
            for chapter in self.script.get("chapters", [])
            for node in chapter.get("nodes", [])
        ]
        progress = self.database.get_progress(self.script["book_id"])
        self.node_index = min(progress["node_index"], len(self.flat_nodes) - 1) if progress else 0

    def current_position(self) -> dict[str, Any] | None:
        """Return current reading position for save slots."""
        if not self.script or not self.flat_nodes:
            return None
        chapter_id, node = self.flat_nodes[self.node_index]
        chapter_info = next(
            (c for c in self.script["chapters"] if c["chapter_id"] == chapter_id), None
        )
        chapter_title = chapter_info["title"] if chapter_info else chapter_id
        return {
            "book_id": self.script["book_id"],
            "chapter_id": chapter_id,
            "chapter_title": chapter_title,
            "node_index": self.node_index,
            "node_text": node.get("text", "")[:30],
        }

    def navigate_to_node(self, node_index: int) -> None:
        """Jump to a specific node index (used for loading saves)."""
        # Load chapters until target node is available
        while node_index >= len(self.flat_nodes) and self._index_dir and self._preload_index < len(self._chapter_files):
            self._load_chapter_file(self._preload_index, self._index_dir)
        if not self.flat_nodes:
            return
        self.node_index = max(0, min(len(self.flat_nodes) - 1, node_index))
        self.show_current_node()

    def show_current_node(self) -> None:
        if not self.script or not self.flat_nodes:
            return
        chapter_id, node = self.flat_nodes[self.node_index]
        chapter_info = next(
            (chapter for chapter in self.script["chapters"] if chapter["chapter_id"] == chapter_id),
            None,
        )
        chapter_title = chapter_info["title"] if chapter_info else chapter_id
        mood = chapter_info.get("mood", "") if chapter_info else ""

        self.chapter_label.setText(chapter_title)
        self.mood_label.setText(f"◆ {mood}" if mood else "")

        # Original vs LLM stats
        metadata = self.script.get("metadata", {})
        orig = metadata.get("original_sentence_count", 0)
        llm = metadata.get("llm_generated_node_count", 0)
        self.ratio_label.setText(f"原文 {orig} 句 / LLM {llm} 句")
        total = sum(c.get("node_count", 0) for c in self._chapter_files) if self._chapter_files else len(self.flat_nodes)
        self.progress_label.setText(f"{self.node_index + 1} / {total}")

        self.speaker_label.setText(str(node.get("speaker", "")))
        self.full_text = str(node.get("text", ""))
        self.visible_chars = 0
        self.text_label.setText("")

        # Apply background & character with fade animation
        target_bg = str(node.get("background", ""))
        target_char = str(node.get("character", ""))

        prev_node = self.flat_nodes[self.node_index - 1][1] if self.node_index > 0 else None
        prev_bg = str(prev_node.get("background", "")) if prev_node else ""
        prev_char = str(prev_node.get("character", "")) if prev_node else ""

        bg_changed = prev_bg != target_bg
        char_changed = prev_char != target_char

        if bg_changed:
            self._crossfade_background(target_bg)
        else:
            self._set_background(target_bg)

        if char_changed:
            self._crossfade_character(target_char)
        else:
            self._set_character(target_char)

        self.timer.start()
        self.database.save_progress(self.script["book_id"], chapter_id, self.node_index)

        # Refresh chapter info panel if visible
        if self.chapter_info_panel.isVisible():
            self._update_chapter_info()

    # ─── background ────────────────────────────────────────────
    def _resolve_background_path(self, background_id: str) -> Path | None:
        if not background_id:
            return None
        bg = next((item for item in self.registry.backgrounds() if item["id"] == background_id), None)
        if bg:
            path = self.root / bg["path"]
            if path.exists():
                return path
            fallback = self.root / bg["source_path"] if bg.get("source_path") else None
            if fallback and fallback.exists():
                return fallback
        # ultimate fallback: first available background
        first = self.registry.first_background_id()
        if first:
            first_bg = next((b for b in self.registry.backgrounds() if b["id"] == first), None)
            if first_bg:
                fallback_path = self.root / first_bg["path"]
                if fallback_path.exists():
                    logging.warning("背景 '%s' 不存在，使用默认背景 '%s'", background_id, first)
                    return fallback_path
        logging.warning("背景素材不存在：%s", background_id)
        return None

    def _set_background(self, background_id: str) -> None:
        path = self._resolve_background_path(background_id)
        if path:
            self.background.setPixmap(QPixmap(str(path)))
        self.bg_opacity.setOpacity(1.0)

    def _crossfade_background(self, background_id: str) -> None:
        path = self._resolve_background_path(background_id)
        if not path:
            return
        pixmap = QPixmap(str(path))
        # fade out, swap, fade in
        fade_out = QPropertyAnimation(self.bg_opacity, b"opacity")
        fade_out.setDuration(FADE_DURATION_MS)
        fade_out.setStartValue(1.0)
        fade_out.setEndValue(0.0)

        fade_in = QPropertyAnimation(self.bg_opacity, b"opacity")
        fade_in.setDuration(FADE_DURATION_MS)
        fade_in.setStartValue(0.0)
        fade_in.setEndValue(1.0)

        def _swap() -> None:
            self.background.setPixmap(pixmap)

        fade_out.finished.connect(_swap)
        fade_out.finished.connect(fade_in.start)
        fade_out.start()
        self._bg_fade_in = fade_in  # keep reference

    # ─── character ─────────────────────────────────────────────
    def _resolve_character_path(self, character_id: str) -> Path | None:
        if not character_id:
            return None
        char = next((item for item in self.registry.characters() if item["id"] == character_id), None)
        if char:
            sprite_path = char.get("sprites", {}).get("normal") if char.get("sprites") else char.get("sprite_path", "")
            if not sprite_path:
                sprite_path = char.get("sprite_path", "")
            path = self.root / sprite_path if sprite_path else None
            if path and path.exists():
                return path
        # fallback: first character
        first = self.registry.first_character_id()
        if first and first != character_id:
            fallback_char = next((c for c in self.registry.characters() if c["id"] == first), None)
            if fallback_char:
                fb_sprite = (
                    fallback_char.get("sprites", {}).get("normal")
                    if fallback_char.get("sprites")
                    else fallback_char.get("sprite_path", "")
                )
                fb_path = self.root / fb_sprite if fb_sprite else None
                if fb_path and fb_path.exists():
                    logging.warning("角色 '%s' 素材缺失，使用默认角色 '%s'", character_id, first)
                    return fb_path
        logging.warning("角色素材不存在：%s", character_id)
        return None

    def _set_character(self, character_id: str) -> None:
        path = self._resolve_character_path(character_id)
        if path:
            pixmap = QPixmap(str(path)).scaledToHeight(SPRITE_HEIGHT, Qt.SmoothTransformation)
            self.character.setPixmap(pixmap)
        self.char_opacity.setOpacity(1.0)

    def _crossfade_character(self, character_id: str) -> None:
        path = self._resolve_character_path(character_id)
        if not path:
            return
        pixmap = QPixmap(str(path)).scaledToHeight(SPRITE_HEIGHT, Qt.SmoothTransformation)

        fade_out = QPropertyAnimation(self.char_opacity, b"opacity")
        fade_out.setDuration(FADE_DURATION_MS)
        fade_out.setStartValue(1.0)
        fade_out.setEndValue(0.0)

        fade_in = QPropertyAnimation(self.char_opacity, b"opacity")
        fade_in.setDuration(FADE_DURATION_MS)
        fade_in.setStartValue(0.0)
        fade_in.setEndValue(1.0)

        def _swap() -> None:
            self.character.setPixmap(pixmap)

        fade_out.finished.connect(_swap)
        fade_out.finished.connect(fade_in.start)
        fade_out.start()
        self._char_fade_in = fade_in

    # ─── typewriter ────────────────────────────────────────────
    def tick_typewriter(self) -> None:
        self.visible_chars += 1
        self.text_label.setText(self.full_text[: self.visible_chars])
        if self.visible_chars >= len(self.full_text):
            self.timer.stop()

    # ─── navigation ───────────────────────────────────────────
    def next_or_skip(self) -> None:
        if self.timer.isActive():
            self.timer.stop()
            self.text_label.setText(self.full_text)
            return
        self.jump_relative(1)

    def previous_node(self) -> None:
        self.jump_relative(-1)

    def jump_relative(self, offset: int) -> None:
        if not self.flat_nodes:
            return
        self.node_index = max(0, min(len(self.flat_nodes) - 1, self.node_index + offset))
        self.show_current_node()

    def favorite_current(self) -> None:
        if not self.script or not self.flat_nodes:
            return
        _, node = self.flat_nodes[self.node_index]
        self.database.add_favorite(self.script["book_id"], node["id"], node.get("text", ""), "")

    # ─── chapter jump ──────────────────────────────────────────
    def _chapter_list(self) -> list[dict[str, Any]]:
        """Build lightweight list of chapters with their start indices."""
        if not self.script:
            return []
        chapters = []
        idx = 0
        for ch in self.script.get("chapters", []):
            node_count = len(ch.get("nodes", []))
            chapters.append({
                "chapter_id": ch["chapter_id"],
                "title": ch.get("title", ch["chapter_id"]),
                "start_index": idx,
                "node_count": node_count,
            })
            idx += node_count
        return chapters

    def _show_chapter_menu(self) -> None:
        chapters = self._chapter_list()
        if not chapters:
            return
        menu = QMenu(self)
        for ch in chapters:
            label = f"{ch['title']} ({ch['node_count']}句)"
            action = QAction(label, menu)
            action.triggered.connect(lambda checked, cid=ch["chapter_id"]: self._jump_to_chapter(cid))
            menu.addAction(action)
        menu.exec(self.chapter_jump_btn.mapToGlobal(self.chapter_jump_btn.rect().bottomLeft()))

    def _jump_to_chapter(self, chapter_id: str) -> None:
        chapters = self._chapter_list()
        target = next((c for c in chapters if c["chapter_id"] == chapter_id), None)
        if target is None:
            return
        # Ensure chapter nodes are loaded
        self.navigate_to_node(target["start_index"])

    # ─── chapter info panel ─────────────────────────────────────

    def _toggle_chapter_info(self) -> None:
        visible = not self.chapter_info_panel.isVisible()
        self.chapter_info_panel.setVisible(visible)
        self.chapter_info_btn.setText("章节信息 ▲" if visible else "章节信息")
        if visible:
            self._update_chapter_info()

    def _update_chapter_info(self) -> None:
        if not self.script or not self.flat_nodes:
            return
        chapter_id, _ = self.flat_nodes[self.node_index]
        chapter_info = next(
            (c for c in self.script.get("chapters", []) if c["chapter_id"] == chapter_id), None
        )
        if not chapter_info:
            return
        title = chapter_info.get("title", chapter_id)
        mood = chapter_info.get("mood", "")
        node_count = len(chapter_info.get("nodes", []))
        self.chapter_info_title.setText(f"{title}\n◆ {mood}  ·  {node_count} 句")

        # Build summary from first few LLM nodes in this chapter
        summary_parts = []
        for node in chapter_info.get("nodes", [])[:6]:
            if node.get("type") != "original_text":
                summary_parts.append(f"• {node.get('text', '')}")
        if summary_parts:
            self.chapter_info_summary.setText("\n".join(summary_parts))
        else:
            # Show first original sentence as context
            first_orig = next(
                (n.get("text", "") for n in chapter_info.get("nodes", []) if n.get("type") == "original_text"), ""
            )
            self.chapter_info_summary.setText(first_orig[:300] if first_orig else "（无概述）")

    # ─── character-voice chat ────────────────────────────────────

    def _send_chat(self) -> None:
        text = self.chat_input.text().strip()
        if not text:
            return
        config_path = self.root / "config" / "llm_config.json"
        if not config_path.exists():
            self.chat_response.setVisible(True)
            self.chat_response.setText("⚠ 请先配置 LLM API Key。")
            return

        # Gather context
        chapter_id, node = self.flat_nodes[self.node_index] if self.flat_nodes else ("", {})
        current_char = str(node.get("character", ""))
        speaker = str(node.get("speaker", current_char))
        book_title = self.script.get("title", "") if self.script else ""

        # Find character display name
        char_info = next(
            (c for c in self.registry.characters() if c["id"] == current_char), None
        )
        char_name = char_info.get("display_name", speaker) if char_info else speaker

        # Build character-voice prompt
        system_msg = (
            f"你正在扮演一本视觉小说中的角色。\n"
            f"书名：《{book_title}》\n"
            f"你扮演的角色：{char_name}\n"
            f"当前章节：{chapter_id}\n\n"
            f"规则：\n"
            f"1. 完全以 {char_name} 的身份和口吻回答问题\n"
            f"2. 保持角色性格一致，可以结合书中情节\n"
            f"3. 用中文回答，2-4句话，语气自然\n"
            f"4. 不要跳出角色，不要提到「这本书」「小说里」等元叙述\n"
            f"5. 如果问题与书中内容无关，以角色的方式自然回应"
        )
        messages = [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": text},
        ]

        self.chat_input.setEnabled(False)
        self.chat_send_btn.setEnabled(False)
        self.chat_response.setVisible(True)
        self.chat_response.setText("...")

        self._chat_thread = QThread(self)
        self._chat_worker = _ChatWorker(config_path, messages)
        self._chat_worker.moveToThread(self._chat_thread)
        self._chat_thread.started.connect(self._chat_worker.run)
        self._chat_worker.finished.connect(self._on_chat_finished)
        self._chat_worker.error.connect(self._on_chat_error)
        self._chat_worker.finished.connect(self._chat_thread.quit)
        self._chat_worker.error.connect(self._chat_thread.quit)
        self._chat_thread.finished.connect(self._chat_thread.deleteLater)
        self._chat_thread.start()

    def _on_chat_finished(self, response: str) -> None:
        self.chat_response.setText(response)
        self.chat_input.setEnabled(True)
        self.chat_send_btn.setEnabled(True)
        self.chat_input.clear()
        self.chat_input.setFocus()

    def _on_chat_error(self, message: str) -> None:
        self.chat_response.setText(f"⚠ {message}")
        self.chat_input.setEnabled(True)
        self.chat_send_btn.setEnabled(True)

    # ─── mouse ──────────────────────────────────────────────────
    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            self.next_or_skip()
        super().mousePressEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        delta = event.angleDelta().y()
        if delta > 0:
            self.previous_node()
        elif delta < 0:
            self.next_or_skip()

    # ─── keyboard ──────────────────────────────────────────────
    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            self.next_or_skip()
        elif event.key() == Qt.Key_Left:
            self.previous_node()
        elif event.key() == Qt.Key_Right:
            self.next_or_skip()
        elif event.key() == Qt.Key_R:
            self.jump_relative(-3)
        elif event.key() == Qt.Key_S:
            self.favorite_current()
        elif event.key() == Qt.Key_Escape:
            self._open_settings()
        else:
            super().keyPressEvent(event)
