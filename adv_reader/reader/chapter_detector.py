from __future__ import annotations

import re


CHAPTER_HEADING_PATTERN = re.compile(
    r"^\s*(第[一二三四五六七八九十百千万零〇\d]+[章节卷部回].*|Chapter\s+\d+.*|CHAPTER\s+\d+.*)\s*$"
)


def split_chapter_blocks(text: str) -> list[tuple[str, str]]:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    chapters: list[tuple[str, list[str]]] = []
    current_title = "正文"
    current_lines: list[str] = []

    for line in lines:
        if CHAPTER_HEADING_PATTERN.match(line):
            if current_lines:
                chapters.append((current_title, current_lines))
            current_title = line.strip()
            current_lines = []
        else:
            current_lines.append(line)

    if current_lines:
        chapters.append((current_title, current_lines))

    result: list[tuple[str, str]] = []
    for index, (title, body_lines) in enumerate(chapters, start=1):
        body = "\n".join(body_lines).strip()
        if not body:
            continue
        if title == "正文" and index == 1:
            title = "第一章"
        result.append((title, body))
    return result or [("第一章", text.strip())]
