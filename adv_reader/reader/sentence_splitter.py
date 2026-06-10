from __future__ import annotations

import re


SENTENCE_PATTERN = re.compile(r".+?(?:[。！？!?；;]|(?<!\w\.\w)\.(?=\s|$)|$)", re.S)


def split_sentences(text: str) -> list[str]:
    cleaned = re.sub(r"[ \t]+", " ", text.replace("\r\n", "\n")).strip()
    cleaned = re.sub(r"\n+", "\n", cleaned)
    sentences: list[str] = []
    for match in SENTENCE_PATTERN.finditer(cleaned):
        sentence = match.group(0).strip()
        if sentence:
            sentences.append(sentence)
    return sentences
