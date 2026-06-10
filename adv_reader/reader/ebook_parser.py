from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from .chapter_detector import split_chapter_blocks
from .models import BookChapter, ParsedBook
from .sentence_splitter import split_sentences


class EbookParseError(RuntimeError):
    pass


def read_text_with_encoding(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "gb18030", "gbk"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise EbookParseError(f"无法识别文本编码：{path}")


MAX_SENTENCES_PER_CHAPTER = 200


def build_parsed_book(title: str, source_path: Path, source_type: str, text: str) -> ParsedBook:
    chapters = [
        BookChapter(
            chapter_id=f"ch{index:03d}",
            title=chapter_title,
            text=chapter_text,
            sentences=split_sentences(chapter_text),
        )
        for index, (chapter_title, chapter_text) in enumerate(split_chapter_blocks(text), start=1)
    ]

    # If chapters are too large (e.g. OCR books without headings),
    # split into manageable sub-chapters for LLM batch processing.
    result: list[BookChapter] = []
    for chapter in chapters:
        if len(chapter.sentences) <= MAX_SENTENCES_PER_CHAPTER:
            result.append(chapter)
        else:
            for i in range(0, len(chapter.sentences), MAX_SENTENCES_PER_CHAPTER):
                sub_sentences = chapter.sentences[i : i + MAX_SENTENCES_PER_CHAPTER]
                sub_text = "\n".join(sub_sentences)
                part = i // MAX_SENTENCES_PER_CHAPTER + 1
                total_parts = (len(chapter.sentences) + MAX_SENTENCES_PER_CHAPTER - 1) // MAX_SENTENCES_PER_CHAPTER
                sub_id = f"{chapter.chapter_id}_p{part:02d}"
                sub_title = f"{chapter.title} ({part}/{total_parts})" if total_parts > 1 else chapter.title
                result.append(
                    BookChapter(
                        chapter_id=sub_id,
                        title=sub_title,
                        text=sub_text,
                        sentences=sub_sentences,
                    )
                )

    return ParsedBook(title=title, source_path=str(source_path), source_type=source_type, chapters=result)


def parse_txt_file(path: Path) -> ParsedBook:
    text = read_text_with_encoding(path)
    return build_parsed_book(path.stem, path, "txt", text)


def _flatten_toc(toc: list) -> list[tuple[str, str]]:
    """Flatten ebooklib TOC into (title, href) pairs, depth-first."""
    entries: list[tuple[str, str]] = []
    for item in toc:
        if isinstance(item, tuple):
            title, children = item
            href = ""
            entries.append((str(title), href))
            entries.extend(_flatten_toc(children))
        elif hasattr(item, "title"):
            entries.append((str(item.title), str(getattr(item, "href", ""))))
        else:
            # Generic Link/Section duck-typing
            try:
                entries.append((str(item.title), str(item.href)))
            except Exception:
                pass
    return entries


def _extract_spine_text(item) -> str | None:
    """Extract readable text from an ebooklib item. Returns None if empty/skip."""
    from bs4 import BeautifulSoup

    content = item.get_content()
    soup = BeautifulSoup(content, "html.parser")
    for tag in soup(["script", "style", "nav", "header", "footer"]):
        tag.decompose()
    text = soup.get_text("\n", strip=True)
    lowered = text[:200].lower()
    if any(keyword in lowered for keyword in ("copyright", "目录", "table of contents")):
        return None
    return text or None


def parse_epub_file(path: Path) -> ParsedBook:
    try:
        from bs4 import BeautifulSoup
        from ebooklib import ITEM_DOCUMENT, epub
    except ImportError as exc:
        raise EbookParseError("解析 EPUB 需要安装 ebooklib 和 beautifulsoup4。") from exc

    try:
        book = epub.read_epub(str(path))
    except Exception as exc:
        raise EbookParseError(f"EPUB 解析失败：{exc}") from exc

    title = path.stem
    metadata_titles = book.get_metadata("DC", "title")
    if metadata_titles:
        title = str(metadata_titles[0][0] or title)

    # Build item lookup: prefer ITEM_DOCUMENT (type 9), but also include
    # items of other types that have text/html media_type (some EPUBs store
    # chapter content as UNKNOWN type but with correct media_type).
    doc_items = book.get_items_of_type(ITEM_DOCUMENT)
    item_by_id = {item.get_id(): item for item in doc_items}
    for item in book.get_items():
        if item.get_id() in item_by_id:
            continue
        if item.media_type and "html" in item.media_type:
            item_by_id[item.get_id()] = item

    # ── use TOC to locate where real content starts ──────────────
    toc_entries = _flatten_toc(getattr(book, "toc", []))
    # Build a set of file names referenced by TOC (without fragments)
    toc_files: set[str] = set()
    for _title, href in toc_entries:
        if href:
            toc_files.add(href.split("#")[0])

    # Walk the spine, collecting (item, text, file_name) tuples.
    # Mark items that are referenced by TOC and contain substantial text.
    spine_data: list[dict] = []
    for spine_item in book.spine:
        item_id = spine_item[0] if isinstance(spine_item, tuple) else spine_item
        item = item_by_id.get(item_id)
        if item is None:
            continue
        text = _extract_spine_text(item)
        if not text:
            continue
        file_name = getattr(item, "file_name", "")
        in_toc = file_name in toc_files
        spine_data.append({"text": text, "file": file_name, "in_toc": in_toc})

    if not spine_data:
        raise EbookParseError("EPUB 中没有找到可读取的正文内容。")

    # Find the first spine index that is referenced in the TOC AND has
    # substantial text (more than a TOC listing). Everything before this
    # is front matter (cover, TOC display, copyright, etc.) and is skipped.
    first_content_idx = 0
    for i, sd in enumerate(spine_data):
        if sd["in_toc"] and len(sd["text"]) > 300:
            first_content_idx = i
            break
    else:
        # No clear TOC boundary found — use first non-trivial page
        for i, sd in enumerate(spine_data):
            if len(sd["text"]) > 200:
                first_content_idx = i
                break

    # Use TOC to group spine items into chapters when possible.
    # When two consecutive TOC-referenced pages exist, items between them
    # belong to the earlier chapter.
    toc_boundaries: list[int] = []
    for i, sd in enumerate(spine_data):
        if i >= first_content_idx and sd["in_toc"] and len(sd["text"]) > 200:
            toc_boundaries.append(i)

    if len(toc_boundaries) >= 2:
        # Build chapters from TOC boundaries: each chapter = spine items
        # from boundary[i] up to (but not including) boundary[i+1]
        chapters: list[BookChapter] = []
        ch_index = 1
        for i, start in enumerate(toc_boundaries):
            end = toc_boundaries[i + 1] if i + 1 < len(toc_boundaries) else len(spine_data)
            ch_text = "\n\n".join(sd["text"] for sd in spine_data[start:end])
            # Find the TOC title for this chapter
            ch_title = f"第{ch_index}章"
            for t_title, t_href in toc_entries:
                if t_href and t_href.split("#")[0] == spine_data[start]["file"]:
                    ch_title = t_title
                    break
            chapters.append(
                BookChapter(
                    chapter_id=f"ch{ch_index:03d}",
                    title=ch_title,
                    text=ch_text,
                    sentences=split_sentences(ch_text),
                )
            )
            ch_index += 1

        # Handle any content BEFORE the first TOC boundary as a preface
        if toc_boundaries[0] > first_content_idx:
            preface_text = "\n\n".join(
                sd["text"] for sd in spine_data[first_content_idx : toc_boundaries[0]]
            )
            if len(preface_text) > 100:
                chapters.insert(
                    0,
                    BookChapter(
                        chapter_id="ch000",
                        title="前言",
                        text=preface_text,
                        sentences=split_sentences(preface_text),
                    ),
                )

        # Filter out TOC display pages, copyright, and other front-matter
        # that were only picked up because they appear in the EPUB TOC.
        # Normalise away full-width spaces (U+3000) common in CJK EPUBs.
        _SKIP_TITLES = ("目录", "目錄", "版权页", "版權頁", "封面", "书名页")

        def _is_skip(title: str, sentence_count: int) -> bool:
            if sentence_count >= 30:
                return False
            clean = title.replace("　", "").replace(" ", "").replace(" ", "")
            return any(kw in clean for kw in _SKIP_TITLES)

        chapters = [ch for ch in chapters if not _is_skip(ch.title, len(ch.sentences))]
        # Re-number chapter IDs after filtering
        for i, ch in enumerate(chapters):
            ch.chapter_id = f"ch{i + 1:03d}"

        # Apply size-based splitting
        return _split_large_chapters(title, path, "epub", chapters)

    # ── Fallback: concatenate and use heading detection ──────────
    blocks = [sd["text"] for sd in spine_data[first_content_idx:]]
    full_text = "\n\n".join(blocks)
    return build_parsed_book(title, path, "epub", full_text)


def _split_large_chapters(
    title: str, source_path: Path, source_type: str, chapters: list[BookChapter]
) -> ParsedBook:
    """Split oversized chapters into manageable sub-chapters."""
    result: list[BookChapter] = []
    for chapter in chapters:
        if len(chapter.sentences) <= MAX_SENTENCES_PER_CHAPTER:
            result.append(chapter)
        else:
            for i in range(0, len(chapter.sentences), MAX_SENTENCES_PER_CHAPTER):
                sub_sentences = chapter.sentences[i : i + MAX_SENTENCES_PER_CHAPTER]
                sub_text = "\n".join(sub_sentences)
                part = i // MAX_SENTENCES_PER_CHAPTER + 1
                total = (len(chapter.sentences) + MAX_SENTENCES_PER_CHAPTER - 1) // MAX_SENTENCES_PER_CHAPTER
                result.append(
                    BookChapter(
                        chapter_id=f"{chapter.chapter_id}_p{part:02d}",
                        title=f"{chapter.title} ({part}/{total})" if total > 1 else chapter.title,
                        text=sub_text,
                        sentences=sub_sentences,
                    )
                )
    return ParsedBook(title=title, source_path=str(source_path), source_type=source_type, chapters=result)


def parse_mobi_file(path: Path) -> ParsedBook:
    converter = shutil.which("ebook-convert")
    if converter is None:
        raise EbookParseError("未找到 Calibre 的 ebook-convert，无法转换 MOBI。请安装 Calibre 后重试。")
    with tempfile.TemporaryDirectory() as tmp:
        output = Path(tmp) / f"{path.stem}.epub"
        result = subprocess.run([converter, str(path), str(output)], capture_output=True, text=True)
        if result.returncode != 0:
            raise EbookParseError(f"MOBI 转换失败：{result.stderr.strip() or result.stdout.strip()}")
        parsed = parse_epub_file(output)
        parsed.source_path = str(path)
        parsed.source_type = "mobi"
        return parsed


def parse_ebook(path: Path) -> ParsedBook:
    suffix = path.suffix.lower()
    if suffix == ".txt":
        return parse_txt_file(path)
    if suffix == ".epub":
        return parse_epub_file(path)
    if suffix == ".mobi":
        return parse_mobi_file(path)
    raise EbookParseError("仅支持 .txt / .epub / .mobi 文件。")
