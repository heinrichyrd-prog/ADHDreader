from __future__ import annotations

from dataclasses import asdict
from typing import Any

from .models import ParsedBook


SYSTEM_PROMPT = """你是一个视觉小说阅读器的剧本导演。你的任务不是改写书籍，而是根据用户选择的阅读情境，为电子书生成少量开场、章节引入、过场和结束语，并为每章指定背景、角色、氛围和演出信息。你必须尽量少生成额外文本，绝大多数阅读内容来自原书。你只能输出严格 JSON，不能输出 Markdown，不能解释。"""


SCRIPT_PLAN_SCHEMA = {
    "book_title": "string",
    "scenario": "classroom | reading_club | library_companion | dorm_night_reading | free_mode",
    "opening_scene": {
        "background": "string",
        "characters": [{"id": "string", "expression": "normal", "position": "center"}],
        "lines": [{"speaker": "string", "character": "string", "text": "string", "type": "llm_intro"}],
    },
    "chapters": [
        {
            "chapter_id": "ch001",
            "chapter_title": "string",
            "default_background": "string",
            "default_character": "string",
            "mood": "calm | serious | warm | mysterious | academic | quiet",
            "chapter_opening": [],
            "mid_chapter_interludes": [],
            "chapter_closing": [],
        }
    ],
}


def chapter_excerpt(text: str) -> dict[str, Any]:
    length = len(text)
    return {
        "start": text[:800],
        "middle": text[max(0, length // 2 - 200) : length // 2 + 200],
        "end": text[-400:],
        "char_count": length,
    }


def build_user_prompt(
    book: ParsedBook,
    scenario: dict[str, Any],
    characters: list[dict[str, Any]],
    backgrounds: list[dict[str, Any]],
) -> str:
    chapter_payload = [
        {
            "chapter_id": chapter.chapter_id,
            "title": chapter.title,
            "sentence_count": len(chapter.sentences),
            "excerpt": chapter_excerpt(chapter.text),
        }
        for chapter in book.chapters
    ]
    payload = {
        "book_title": book.title,
        "scenario": scenario,
        "characters": characters,
        "backgrounds": backgrounds,
        "chapters": chapter_payload,
        "original_text_protection": {
            "do_not_rewrite_original_text": True,
            "original_text_ratio_minimum": 0.9,
            "max_mid_chapter_interludes_per_chapter": 2,
        },
        "required_json_schema": SCRIPT_PLAN_SCHEMA,
    }
    return repr(payload)


def build_messages(
    book: ParsedBook,
    scenario: dict[str, Any],
    characters: list[dict[str, Any]],
    backgrounds: list[dict[str, Any]],
) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(book, scenario, characters, backgrounds)},
    ]
