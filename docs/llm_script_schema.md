# LLM 剧本规划与播放脚本 Schema

## LLM 剧本规划

LLM 必须输出严格 JSON，不得输出 Markdown 或解释文字。

```json
{
  "book_title": "string",
  "scenario": "classroom | reading_club | library_companion | dorm_night_reading | free_mode",
  "opening_scene": {
    "background": "string",
    "characters": [
      {
        "id": "string",
        "expression": "normal",
        "position": "center"
      }
    ],
    "lines": [
      {
        "speaker": "string",
        "character": "string",
        "text": "string",
        "type": "llm_intro"
      }
    ]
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
      "chapter_closing": []
    }
  ]
}
```

## 最终 reading_script.json

`reading_script.json` 由本地代码生成，包含 LLM 插入节点和原文节点。所有 `original_text` 节点的 `text` 字段必须来自 `original_sentences.json`。

节点类型：

- `llm_intro`
- `llm_chapter_opening`
- `original_text`
- `llm_interlude`
- `llm_chapter_closing`
