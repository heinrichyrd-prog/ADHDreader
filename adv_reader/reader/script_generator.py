from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from .director_engine import expression_for_text, normalize_position
from .models import ParsedBook, ScriptPlan, ScriptPlanChapter


def book_id_from_title(title: str) -> str:
    ascii_slug = re.sub(r"[^a-zA-Z0-9]+", "_", title).strip("_").lower()
    if ascii_slug:
        return ascii_slug
    # Fallback for non-ASCII titles (Chinese, Japanese, etc.):
    # use MD5 hash so each book gets a unique, stable ID.
    return "book_" + hashlib.md5(title.encode("utf-8")).hexdigest()[:8]


def plan_chapter_by_id(plan: ScriptPlan) -> dict[str, ScriptPlanChapter]:
    return {chapter.chapter_id: chapter for chapter in plan.chapters}


def make_node(
    node_id: str,
    node_type: str,
    text: str,
    speaker: str,
    character: str,
    background: str,
    expression: str = "normal",
    position: str = "center",
    transition: str = "none",
) -> dict[str, Any]:
    return {
        "id": node_id,
        "type": node_type,
        "speaker": speaker,
        "character": character,
        "expression": expression,
        "background": background,
        "position": normalize_position(position),
        "transition": transition,
        "text": text,
    }


def interlude_node(
    chapter_id: str,
    index: int,
    node_type: str,
    line: dict[str, Any],
    default_character: str,
    default_background: str,
) -> dict[str, Any]:
    character = str(line.get("character") or default_character)
    return make_node(
        node_id=f"{chapter_id}_{node_type}_{index:03d}",
        node_type=str(line.get("type") or node_type),
        text=str(line.get("text", "")),
        speaker=str(line.get("speaker") or character),
        character=character,
        background=str(line.get("background") or default_background),
        expression=str(line.get("expression") or "normal"),
        position=str(line.get("position") or "center"),
        transition=str(line.get("transition") or "fade"),
    )


def _min_since_change(history: list[str], current: str) -> int:
    """Count consecutive trailing occurrences of *current* in *history*."""
    count = 0
    for item in reversed(history):
        if item == current:
            count += 1
        else:
            break
    return count


def build_chapter_nodes(
    chapter: Any,  # BookChapter
    plan_chapter: ScriptPlanChapter | None,
) -> list[dict[str, Any]]:
    """Build node list for a single chapter, handling intra-chapter switching."""
    if plan_chapter is None:
        default_background = ""
        default_character = ""
        opening_lines: list[dict[str, Any]] = []
        interludes_by_sentence: dict[int, dict[str, Any]] = {}
        closing_lines: list[dict[str, Any]] = []
    else:
        default_background = plan_chapter.default_background
        default_character = plan_chapter.default_character
        opening_lines = plan_chapter.chapter_opening[:1]
        interludes_by_sentence = {
            int(line.get("after_sentence_index", -1)): line
            for line in plan_chapter.mid_chapter_interludes[:2]
            if isinstance(line.get("after_sentence_index", -1), int)
        }
        closing_lines = plan_chapter.chapter_closing[:1]

    nodes: list[dict[str, Any]] = []
    bg_history: list[str] = []   # tracks background used per node
    ch_history: list[str] = []   # tracks character used per node
    MIN_CHAR_SENTENCES = 3
    MIN_BG_SENTENCES = 10

    def _add_node(node: dict[str, Any]) -> None:
        nodes.append(node)
        bg_history.append(node["background"])
        ch_history.append(node["character"])

    def _can_switch_char(new_char: str) -> bool:
        current = ch_history[-1] if ch_history else ""
        if not current or new_char == current:
            return True
        return _min_since_change(ch_history, current) >= MIN_CHAR_SENTENCES

    def _can_switch_bg(new_bg: str) -> bool:
        current = bg_history[-1] if bg_history else ""
        if not current or new_bg == current:
            return True
        return _min_since_change(bg_history, current) >= MIN_BG_SENTENCES

    current_bg = default_background
    current_char = default_character

    # --- chapter opening ---
    for index, line in enumerate(opening_lines, start=1):
        candidate_char = str(line.get("character") or current_char)
        candidate_bg = str(line.get("background") or current_bg)
        if _can_switch_char(candidate_char):
            current_char = candidate_char
        if _can_switch_bg(candidate_bg):
            current_bg = candidate_bg
        _add_node(
            interlude_node(
                chapter.chapter_id, index, "llm_chapter_opening",
                line, current_char, current_bg,
            )
        )

    # --- original sentences + mid-chapter interludes ---
    for sentence_index, sentence in enumerate(chapter.sentences, start=1):
        # Determine if an interlude after this sentence suggests a switch
        interlude = interludes_by_sentence.get(sentence_index)
        if interlude:
            interlude_bg = str(interlude.get("background") or current_bg)
            interlude_char = str(interlude.get("character") or current_char)
            # We can switch at interlude points more freely
            if _can_switch_bg(interlude_bg):
                current_bg = interlude_bg
            if _can_switch_char(interlude_char):
                current_char = interlude_char

        expression = expression_for_text(sentence)
        _add_node(
            make_node(
                node_id=f"{chapter.chapter_id}_s{sentence_index:04d}",
                node_type="original_text",
                text=sentence,
                speaker=current_char,
                character=current_char,
                background=current_bg,
                expression=expression,
            )
        )

        # Insert the interlude after this sentence
        if interlude:
            _add_node(
                interlude_node(
                    chapter.chapter_id, sentence_index, "llm_interlude",
                    interlude, current_char, current_bg,
                )
            )

    # --- chapter closing ---
    for index, line in enumerate(closing_lines, start=1):
        candidate_char = str(line.get("character") or current_char)
        candidate_bg = str(line.get("background") or current_bg)
        if _can_switch_char(candidate_char):
            current_char = candidate_char
        if _can_switch_bg(candidate_bg):
            current_bg = candidate_bg
        _add_node(
            interlude_node(
                chapter.chapter_id, index, "llm_chapter_closing",
                line, current_char, current_bg,
            )
        )

    return nodes


def build_reading_script(book: ParsedBook, plan: ScriptPlan, output_dir: Path) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    original_sentences: list[str] = [
        sentence for chapter in book.chapters for sentence in chapter.sentences
    ]
    plan_by_id = plan_chapter_by_id(plan)

    chapters_payload: list[dict[str, Any]] = []
    llm_node_count = 0

    for chapter in book.chapters:
        plan_chapter = plan_by_id.get(chapter.chapter_id)
        default_background = plan_chapter.default_background if plan_chapter else ""
        default_character = plan_chapter.default_character if plan_chapter else ""

        nodes = build_chapter_nodes(chapter, plan_chapter)

        chapters_payload.append(
            {
                "chapter_id": chapter.chapter_id,
                "title": chapter.title,
                "default_background": default_background,
                "default_character": default_character,
                "mood": plan_chapter.mood if plan_chapter else "quiet",
                "nodes": nodes,
            }
        )

    # Count LLM-generated nodes
    for ch in chapters_payload:
        for node in ch["nodes"]:
            if node["type"] != "original_text":
                llm_node_count += 1

    total_nodes = sum(len(chapter["nodes"]) for chapter in chapters_payload)
    original_text_ratio = len(original_sentences) / total_nodes if total_nodes else 0

    # --- opening scene ---
    opening_nodes: list[dict[str, Any]] = []
    opening_scene = plan.opening_scene if plan.opening_scene else {}
    opening_lines = opening_scene.get("lines") or []
    opening_bg = str(opening_scene.get("background") or "")
    for index, line in enumerate(opening_lines, start=1):
        character = str(line.get("character") or "")
        opening_nodes.append(
            make_node(
                node_id=f"intro_{index:03d}",
                node_type=str(line.get("type") or "llm_intro"),
                text=str(line.get("text", "")),
                speaker=str(line.get("speaker") or character),
                character=character,
                background=str(line.get("background") or opening_bg),
                expression=str(line.get("expression") or "normal"),
                position=str(line.get("position") or "center"),
                transition="fade",
            )
        )
        llm_node_count += 1

    if opening_nodes:
        # Prepend opening chapter
        chapters_payload.insert(
            0,
            {
                "chapter_id": "opening",
                "title": "开场",
                "default_background": opening_bg,
                "default_character": "",
                "mood": "calm",
                "nodes": opening_nodes,
            },
        )
        total_nodes += len(opening_nodes)

    script = {
        "book_id": book_id_from_title(book.title),
        "title": book.title,
        "scenario": plan.scenario,
        "original_text_ratio": round(original_text_ratio, 4),
        "metadata": {
            "original_sentence_count": len(original_sentences),
            "llm_generated_node_count": llm_node_count,
            "original_text_ratio": round(original_text_ratio, 4),
            "warnings": ["original_text_ratio below 0.9"] if original_text_ratio < 0.9 else [],
        },
        "chapters": chapters_payload,
    }

    original_payload = {
        "book_id": script["book_id"],
        "title": book.title,
        "sentences": original_sentences,
    }
    (output_dir / "original_sentences.json").write_text(
        json.dumps(original_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (output_dir / "reading_script.json").write_text(
        json.dumps(script, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    # --- write per-chapter files for fast loading ---
    index_chapters: list[dict[str, Any]] = []
    for chapter in chapters_payload:
        chapter_id = chapter["chapter_id"]
        chapter_file = f"chapter_{chapter_id}.json"
        # Write individual chapter file (nodes only)
        (output_dir / chapter_file).write_text(
            json.dumps(chapter, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        index_chapters.append({
            "chapter_id": chapter_id,
            "title": chapter["title"],
            "default_background": chapter.get("default_background", ""),
            "default_character": chapter.get("default_character", ""),
            "mood": chapter.get("mood", "quiet"),
            "node_count": len(chapter.get("nodes", [])),
            "file": chapter_file,
        })

    index_payload = {
        "book_id": script["book_id"],
        "title": script["title"],
        "scenario": script["scenario"],
        "original_text_ratio": script["original_text_ratio"],
        "metadata": script["metadata"],
        "chapters": index_chapters,
    }
    (output_dir / "index.json").write_text(
        json.dumps(index_payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    return script
