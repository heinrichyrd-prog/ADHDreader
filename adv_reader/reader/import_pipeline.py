from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path
from typing import Any, Callable

from .asset_registry import AssetRegistry
from .database import AppDatabase
from .ebook_parser import parse_ebook
from .llm_client import LLMConfig, LLMError, OpenAICompatibleClient
from .llm_prompt_builder import build_messages
from .models import ParsedBook, ScriptPlan
from .script_generator import book_id_from_title, build_reading_script


BATCH_SIZE = 8  # process up to 8 chapters per LLM call


class ImportPipelineError(RuntimeError):
    pass


class ImportPipeline:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.registry = AssetRegistry(root)
        self.database = AppDatabase(root / "data" / "database.sqlite")
        self.database.initialize()

    def parse(self, source_path: Path) -> ParsedBook:
        return parse_ebook(source_path)

    def _filter_assets_for_scenario(
        self, scenario: dict[str, Any]
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Filter characters and backgrounds to scenario candidates if available."""
        all_characters = self.registry.characters()
        all_backgrounds = self.registry.backgrounds()

        char_candidates = scenario.get("default_character_candidates") or []
        bg_candidates = scenario.get("default_background_candidates") or []

        if char_candidates:
            char_ids = set(char_candidates)
            characters = [c for c in all_characters if c["id"] in char_ids]
        else:
            characters = all_characters

        if bg_candidates:
            bg_ids = set(bg_candidates)
            backgrounds = [b for b in all_backgrounds if b["id"] in bg_ids]
        else:
            backgrounds = all_backgrounds

        # Fallback: always include all characters/backgrounds as context so LLM
        # can still reference them if needed, but put candidates first as primary.
        return characters if characters else all_characters, backgrounds if backgrounds else all_backgrounds

    def _call_llm_for_plan(
        self,
        book: ParsedBook,
        scenario: dict[str, Any],
        characters: list[dict[str, Any]],
        backgrounds: list[dict[str, Any]],
        config: LLMConfig,
        progress_callback: Callable[[int, int, str], None] | None = None,
        cancel_flag: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        """Call LLM, using batch mode when chapter count exceeds BATCH_SIZE."""
        client = OpenAICompatibleClient(config)

        if len(book.chapters) <= BATCH_SIZE:
            if progress_callback:
                progress_callback(1, 1, "正在调用 LLM 生成剧本...")
            messages = build_messages(book, scenario, characters, backgrounds)
            result = client.generate_json(messages)
            if progress_callback:
                progress_callback(1, 1, "LLM 返回结果，正在构建剧本...")
            return result

        # Batch mode: process chapters in groups, then merge
        total_batches = len(book.chapters) // BATCH_SIZE + (1 if len(book.chapters) % BATCH_SIZE else 0)
        logging.info(
            "长书模式：%d 章，分 %d 批次处理，每批最多 %d 章",
            len(book.chapters),
            total_batches,
            BATCH_SIZE,
        )
        chapter_batches = [
            book.chapters[i : i + BATCH_SIZE]
            for i in range(0, len(book.chapters), BATCH_SIZE)
        ]

        merged: dict[str, Any] = {
            "book_title": book.title,
            "scenario": scenario.get("id", "reading_club"),
            "opening_scene": {},
            "chapters": [],
        }

        for batch_index, batch in enumerate(chapter_batches):
            if cancel_flag and cancel_flag():
                raise ImportPipelineError("用户取消了剧本生成。")

            if progress_callback:
                progress_callback(
                    batch_index + 1, total_batches,
                    f"正在生成第 {batch_index + 1}/{total_batches} 批章节 ({len(batch)} 章)...",
                )

            logging.info("处理第 %d/%d 批章节...", batch_index + 1, total_batches)
            batch_book = ParsedBook(
                title=book.title,
                source_path=book.source_path,
                source_type=book.source_type,
                chapters=list(batch),
            )
            messages = build_messages(batch_book, scenario, characters, backgrounds)
            try:
                batch_result = client.generate_json(messages)
            except LLMError:
                raise
            except Exception as exc:
                raise ImportPipelineError(f"批次 {batch_index + 1} 生成失败：{exc}") from exc

            # Merge opening_scene from first batch only
            if batch_index == 0:
                merged["opening_scene"] = batch_result.get("opening_scene") or {}
            merged["chapters"].extend(batch_result.get("chapters") or [])

            if progress_callback:
                progress_callback(
                    batch_index + 1, total_batches,
                    f"第 {batch_index + 1}/{total_batches} 批完成。",
                )

        return merged

    def generate_script(
        self,
        book: ParsedBook,
        scenario_id: str,
        llm_config_path: Path,
        progress_callback: Callable[[int, int, str], None] | None = None,
        cancel_flag: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        scenarios = self.registry.scenarios()
        scenario = next((item for item in scenarios if item["id"] == scenario_id), None)
        if scenario is None:
            raise ImportPipelineError(f"未知阅读情境：{scenario_id}")

        # Filter assets to scenario candidates
        characters, backgrounds = self._filter_assets_for_scenario(scenario)

        config = LLMConfig.load(llm_config_path)

        try:
            plan_payload = self._call_llm_for_plan(
                book, scenario, characters, backgrounds, config,
                progress_callback=progress_callback,
                cancel_flag=cancel_flag,
            )
        except LLMError:
            raise
        except Exception as exc:
            raise ImportPipelineError(f"生成剧本失败：{exc}") from exc

        plan = ScriptPlan.from_dict(plan_payload)
        if not plan.chapters:
            raise ImportPipelineError("LLM 返回的章节规划为空。")

        if progress_callback:
            progress_callback(0, 0, "正在构建 reading_script.json...")

        book_id = book_id_from_title(book.title)
        output_dir = self.root / "data" / "scripts" / book_id
        script = build_reading_script(book, plan, output_dir)
        self._persist_import(book, scenario_id, output_dir / "reading_script.json", script)
        self._copy_source(book)
        return script

    def regenerate_script(
        self,
        book_id: str,
        llm_config_path: Path,
        progress_callback: Callable[[int, int, str], None] | None = None,
        cancel_flag: Callable[[], bool] | None = None,
    ) -> dict[str, Any] | None:
        """Re-generate script for an already-imported book."""
        record = self.database.get_book(book_id)
        if not record:
            raise ImportPipelineError(f"未找到书籍记录：{book_id}")

        source_path = Path(record["source_path"])
        if not source_path.exists():
            raise ImportPipelineError(f"源文件不存在：{source_path}")

        book = self.parse(source_path)
        scenario_id = record["scenario"]
        return self.generate_script(
            book, scenario_id, llm_config_path,
            progress_callback=progress_callback,
            cancel_flag=cancel_flag,
        )

    def _copy_source(self, book: ParsedBook) -> None:
        source = Path(book.source_path)
        target_dir = self.root / "data" / "books"
        target_dir.mkdir(parents=True, exist_ok=True)
        if source.exists():
            shutil.copy2(source, target_dir / source.name)

    def _persist_import(
        self, book: ParsedBook, scenario_id: str, script_path: Path, script: dict[str, Any]
    ) -> None:
        metadata = script["metadata"]
        self.database.upsert_book(
            {
                "id": script["book_id"],
                "title": book.title,
                "source_path": book.source_path,
                "source_type": book.source_type,
                "scenario": scenario_id,
                "script_path": str(script_path),
                "original_sentence_count": metadata["original_sentence_count"],
                "llm_generated_node_count": metadata["llm_generated_node_count"],
                "original_text_ratio": metadata["original_text_ratio"],
            }
        )

    def preview(self, book: ParsedBook) -> dict[str, Any]:
        return {
            "title": book.title,
            "chapter_count": len(book.chapters),
            "total_sentence_count": book.total_sentence_count,
            "first_20_sentences": [
                sentence for chapter in book.chapters for sentence in chapter.sentences
            ][:20],
        }
