import json
from pathlib import Path

from adv_reader.reader.database import AppDatabase
from adv_reader.reader.ebook_parser import parse_txt_file
from adv_reader.reader.models import BookChapter, ParsedBook, ScriptPlan, ScriptPlanChapter
from adv_reader.reader.script_generator import build_reading_script
from adv_reader.reader.sentence_splitter import split_sentences


def test_parse_txt_file_detects_chapters_and_sentences(tmp_path: Path) -> None:
    source = tmp_path / "sample.txt"
    source.write_text(
        "\n".join(
            [
                "第一章 图书馆",
                "旧书店的门铃响了一声。森田理奈抬起头。",
                "",
                "第二章 教室",
                "雨声落在窗边。讲义安静地摊开。",
            ]
        ),
        encoding="utf-8",
    )

    book = parse_txt_file(source)

    assert book.title == "sample"
    assert [chapter.title for chapter in book.chapters] == ["第一章 图书馆", "第二章 教室"]
    assert book.chapters[0].sentences == ["旧书店的门铃响了一声。", "森田理奈抬起头。"]
    assert book.total_sentence_count == 4


def test_split_sentences_handles_chinese_and_ascii_punctuation() -> None:
    sentences = split_sentences("第一句。第二句！Is this third? yes.")

    assert sentences == ["第一句。", "第二句！", "Is this third?", "yes."]


def test_build_reading_script_preserves_original_sentences_and_ratio(tmp_path: Path) -> None:
    sentences = [f"第{index}句原文。" for index in range(1, 11)]
    book = ParsedBook(
        title="示例书籍",
        source_path=str(tmp_path / "book.txt"),
        source_type="txt",
        chapters=[
            BookChapter(
                chapter_id="ch001",
                title="第一章",
                text="".join(sentences),
                sentences=sentences,
            )
        ],
    )
    plan = ScriptPlan(
        book_title="示例书籍",
        scenario="reading_club",
        opening_scene={},
        chapters=[
            ScriptPlanChapter(
                chapter_id="ch001",
                chapter_title="第一章",
                default_background="library_day",
                default_character="morita_rina",
                mood="quiet",
                chapter_opening=[
                    {
                        "speaker": "森田理奈",
                        "character": "morita_rina",
                        "expression": "normal",
                        "text": "今天从第一章开始。",
                        "type": "llm_chapter_opening",
                    }
                ],
                mid_chapter_interludes=[],
                chapter_closing=[],
            )
        ],
    )

    output_dir = tmp_path / "script"
    script = build_reading_script(book, plan, output_dir)
    original_sentences = json.loads((output_dir / "original_sentences.json").read_text(encoding="utf-8"))

    original_nodes = [
        node
        for chapter in script["chapters"]
        for node in chapter["nodes"]
        if node["type"] == "original_text"
    ]

    assert [node["text"] for node in original_nodes] == original_sentences["sentences"]
    assert script["original_text_ratio"] >= 0.9
    assert (output_dir / "reading_script.json").exists()


def test_database_persists_book_progress_and_favorites(tmp_path: Path) -> None:
    db = AppDatabase(tmp_path / "database.sqlite")
    db.initialize()

    db.upsert_book(
        {
            "id": "sample_book",
            "title": "示例书籍",
            "source_path": "samples/sample_book.txt",
            "source_type": "txt",
            "scenario": "reading_club",
            "script_path": "data/scripts/sample_book/reading_script.json",
            "original_sentence_count": 10,
            "llm_generated_node_count": 1,
            "original_text_ratio": 0.91,
        }
    )
    db.save_progress("sample_book", "ch001", 5)
    db.add_favorite("sample_book", "ch001_s0005", "一句值得记住的话。", "")

    assert db.get_progress("sample_book") == {"chapter_id": "ch001", "node_index": 5}
    favorites = db.list_favorites("sample_book")
    assert favorites[0]["node_id"] == "ch001_s0005"
