# LLM 驱动 ADV 阅读器 MVP 设计

本项目实现一个桌面端视觉小说式电子书阅读器。导入阶段解析书籍并调用 OpenAI-compatible LLM 生成全书级阅读剧本规划；播放阶段只读取本地 `reading_script.json`，不实时调用 LLM。

## 核心边界

- 支持 `.txt`、`.epub`、`.mobi` 导入。
- `.mobi` 依赖 Calibre `ebook-convert` 转换，不处理 DRM。
- LLM 只在导入和生成剧本阶段调用。
- 原文句子保存到 `original_sentences.json`，`reading_script.json` 中的 `original_text` 必须逐句完全一致。
- 默认要求原文节点占比不低于 0.9，低于该值会在脚本 metadata 中写入警告。

## 模块

- `reader/ebook_parser.py`：电子书解析。
- `reader/sentence_splitter.py`：句子拆分。
- `reader/llm_prompt_builder.py`：构造系统提示词和用户提示词。
- `reader/llm_client.py`：OpenAI-compatible API 调用。
- `reader/script_generator.py`：合并 LLM 规划与原文句子，输出播放脚本。
- `reader/director_engine.py`：本地补全表情、站位和基础演出信息。
- `reader/database.py`：SQLite 保存书籍、进度、收藏和设置。
- `ui/`：PySide6 导入向导、播放器和设置窗口。
