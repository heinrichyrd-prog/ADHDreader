from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class BookChapter:
    chapter_id: str
    title: str
    text: str
    sentences: list[str] = field(default_factory=list)


@dataclass
class ParsedBook:
    title: str
    source_path: str
    source_type: str
    chapters: list[BookChapter]

    @property
    def total_sentence_count(self) -> int:
        return sum(len(chapter.sentences) for chapter in self.chapters)


@dataclass
class ScriptPlanChapter:
    chapter_id: str
    chapter_title: str
    default_background: str
    default_character: str
    mood: str
    chapter_opening: list[dict[str, Any]] = field(default_factory=list)
    mid_chapter_interludes: list[dict[str, Any]] = field(default_factory=list)
    chapter_closing: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class ScriptPlan:
    book_title: str
    scenario: str
    opening_scene: dict[str, Any]
    chapters: list[ScriptPlanChapter]

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "ScriptPlan":
        return cls(
            book_title=str(payload.get("book_title", "")),
            scenario=str(payload.get("scenario", "reading_club")),
            opening_scene=dict(payload.get("opening_scene") or {}),
            chapters=[
                ScriptPlanChapter(
                    chapter_id=str(chapter.get("chapter_id", f"ch{index + 1:03d}")),
                    chapter_title=str(chapter.get("chapter_title") or chapter.get("title") or f"Chapter {index + 1}"),
                    default_background=str(chapter.get("default_background", "")),
                    default_character=str(chapter.get("default_character", "")),
                    mood=str(chapter.get("mood", "quiet")),
                    chapter_opening=list(chapter.get("chapter_opening") or []),
                    mid_chapter_interludes=list(chapter.get("mid_chapter_interludes") or []),
                    chapter_closing=list(chapter.get("chapter_closing") or []),
                )
                for index, chapter in enumerate(payload.get("chapters") or [])
            ],
        )
