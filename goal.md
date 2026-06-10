请开发一个第一版 MVP：LLM 驱动的 ADV/Galgame 风格电子书阅读器。

项目定位：
这是一个桌面端视觉小说式阅读器。用户可以导入 txt、epub、mobi 电子书，软件将正文拆分成章节和句子，并在导入阶段调用 LLM 生成“阅读剧本”。阅读过程中，画面像 galgame 一样播放：每章有背景，画面中至少有一名角色，原书句子以角色朗读/讲述的方式逐句显示。软件会在章节开始、章节切换、场景变化时插入少量由 LLM 生成的引入、过场或讨论台词，但绝大多数内容必须保持为拆分后的原书原文。

重要原则：

1. 第一版必须有 LLM API。
2. LLM 只在“导入书籍 / 生成剧本”阶段调用。
3. 阅读播放阶段不得实时调用 LLM。
4. LLM 不允许大规模改写原书。
5. LLM 生成内容只用于：

   * 开场引入
   * 章节导入
   * 少量读书会/课堂/陪读过场
   * 章节结束后的简短过渡
   * 背景、角色、表情、站位、转场等演出标签
6. 原书原文必须占主要内容，建议默认不少于 90%。
7. 生成剧本后保存为 reading_script.json，前端只读取该剧本播放。
8. 支持用户重新生成剧本。
9. 支持用户手动修改每章的背景、主讲角色和阅读情境。

技术栈：

* Python 3.11+
* PySide6
* SQLite
* JSON 配置
* 不使用 Web UI
* 需要提供 README.md 和 sample 数据

支持格式：

1. txt：

   * 直接读取 UTF-8 / GBK / 自动编码检测。
2. epub：

   * 使用 ebooklib + BeautifulSoup 提取正文。
   * 按 spine 顺序读取章节。
   * 去除 HTML 标签、目录、脚注、版权页等明显非正文内容。
3. mobi：

   * 第一版允许依赖 Calibre 的 ebook-convert 命令行工具转换为 epub 或 txt。
   * 如果本机未安装 ebook-convert，需要在 UI 中给出明确提示。
   * 不支持也不允许绕过 DRM。
   * 只处理用户自己拥有的无 DRM 文件。

项目目录结构建议：
adv_reader/
main.py
requirements.txt
README.md
config/
app_config.json
llm_config.example.json
reader/
import_pipeline.py
ebook_parser.py
sentence_splitter.py
chapter_detector.py
llm_client.py
llm_prompt_builder.py
script_generator.py
director_engine.py
asset_registry.py
database.py
models.py
ui/
main_window.py
import_wizard.py
scenario_select_page.py
script_generation_page.py
adv_player.py
settings_dialog.py
styles.qss
assets/
backgrounds/
characters/
sprites/
metadata/
characters.json
backgrounds.json
scenarios.json
data/
books/
scripts/
database.sqlite
samples/
sample_book.txt
docs/
design.md
llm_script_schema.md

核心功能流程：

一、导入向导

用户点击“导入书籍”后进入导入向导：

1. 选择文件：

   * 支持 .txt / .epub / .mobi。
2. 解析文件：

   * 提取书名。
   * 提取章节。
   * 清洗正文。
   * 拆分句子。
3. 预览解析结果：

   * 显示书名。
   * 显示章节数量。
   * 显示前 20 句预览。
   * 显示估算总句数。
4. 选择阅读情境：
   用户必须在整本书开始前选择一种 ADV 包装情境。第一版至少提供：

   * classroom：上课模式
   * reading_club：读书会模式
   * library_companion：图书馆陪读模式
   * dorm_night_reading：宿舍夜读模式
   * free_mode：自由陪读模式

二、阅读情境说明

1. classroom / 上课模式：
   整本书被包装成一门课的阅读材料。角色像老师、助教或同学一样带读。章节开始时可以有一句“今天我们读到这里”的引入，但正文仍然保持原文逐句推进。

2. reading_club / 读书会模式：
   角色们像读书会成员一样围绕一本书进行阅读。章节开始和结束可以出现少量讨论，但不要频繁打断正文。

3. library_companion / 图书馆陪读模式：
   角色像图书馆里的陪读者或书店打工学生，安静地陪用户读书。插入台词要更少、更轻。

4. dorm_night_reading / 宿舍夜读模式：
   氛围更安静、夜晚、私密，适合小说、文学、随笔。角色可以在章节间做很短的陪读式过渡。

5. free_mode / 自由陪读模式：
   只根据文本内容选择背景和角色，不额外强化课堂或读书会设定。

三、LLM 生成策略

LLM 调用必须尽可能少，不能每句话调用。

推荐导入期流程：

1. 本地解析：

   * 先完整解析书籍。
   * 得到 chapters 和 sentences。
2. 本地生成章节摘要输入：
   对每章只取：

   * 章节标题
   * 章节前 800 字
   * 章节中间 400 字
   * 章节后 400 字
   * 关键词统计
   * 句子数量
3. 调用 LLM 生成全书级剧本规划：
   输入：

   * 书名
   * 目录
   * 用户选择的阅读情境
   * 可用角色列表
   * 可用背景列表
   * 每章简短摘录
     输出：
   * 全书 opening scene
   * 每章 default_background
   * 每章 default_character
   * 每章 mood
   * 每章 opening_interlude
   * 每章 closing_interlude
   * 少量建议切换点
4. 本地规则把原书句子插入剧本：

   * 每个原书句子作为 original_text 节点。
   * LLM 生成内容作为 interlude 节点。
   * 默认每章只允许：

     * 1 个 chapter_opening
     * 0 到 2 个 mid_chapter_interlude
     * 1 个 chapter_closing
   * 默认 interlude 总量不得超过全书节点数的 10%。
5. 对于非常长的书：

   * 按批次生成章节规划。
   * 每次最多处理 5 到 10 章。
   * 不逐句发送给 LLM。
6. 生成 reading_script.json。
7. 阅读时只播放 reading_script.json。

四、LLM 配置

需要支持 OpenAI-compatible API：

配置项包括：

* base_url
* api_key
* model
* temperature
* max_tokens
* timeout
* enable_llm

配置文件：
config/llm_config.example.json

示例：

{
"base_url": "https://api.openai.com/v1",
"api_key": "",
"model": "gpt-4.1-mini",
"temperature": 0.4,
"max_tokens": 6000,
"timeout": 120,
"enable_llm": true
}

如果没有配置 API Key：

* 第一版仍然可以解析书籍。
* 但生成 ADV 剧本时必须提示用户配置 LLM。
* 可以提供“仅本地预览解析结果”，但不能进入完整 ADV 剧本生成。

五、LLM 输出要求

LLM 必须输出严格 JSON，不要输出 Markdown。

剧本规划 JSON schema：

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
"chapter_opening": [
{
"speaker": "string",
"character": "string",
"expression": "normal",
"text": "string",
"type": "llm_chapter_opening"
}
],
"mid_chapter_interludes": [
{
"after_sentence_index": 120,
"speaker": "string",
"character": "string",
"expression": "thinking",
"text": "string",
"type": "llm_interlude"
}
],
"chapter_closing": [
{
"speaker": "string",
"character": "string",
"expression": "normal",
"text": "string",
"type": "llm_chapter_closing"
}
]
}
]
}

六、最终 reading_script.json 要求

最终播放脚本必须包含原书句子和 LLM 插入句子。

节点类型：

* llm_intro
* llm_chapter_opening
* original_text
* llm_interlude
* llm_chapter_closing

reading_script.json 示例：

{
"book_id": "sample_book",
"title": "示例书籍",
"scenario": "reading_club",
"original_text_ratio": 0.93,
"chapters": [
{
"chapter_id": "ch001",
"title": "第一章",
"default_background": "library_day",
"default_character": "morita_rina",
"nodes": [
{
"id": "ch001_intro_001",
"type": "llm_chapter_opening",
"speaker": "森田理奈",
"character": "morita_rina",
"expression": "normal",
"background": "library_day",
"position": "center",
"transition": "fade",
"text": "今天的读书会从第一章开始。我们先慢慢读，不急着下结论。"
},
{
"id": "ch001_s0001",
"type": "original_text",
"speaker": "森田理奈",
"character": "morita_rina",
"expression": "normal",
"background": "library_day",
"position": "center",
"transition": "none",
"text": "旧书店的门铃响了一声。"
}
]
}
]
}

七、原文保护要求

必须实现 Original Text Protection：

1. 原书正文拆句后保存为 original_sentences.json。
2. reading_script.json 中所有 original_text 节点的 text 必须和 original_sentences.json 中对应句子完全一致。
3. LLM 不允许修改 original_text。
4. 如果 LLM 输出疑似改写原文，丢弃相关内容，只保留演出标签。
5. 在 metadata 中记录：

   * original_sentence_count
   * llm_generated_node_count
   * original_text_ratio
6. 如果 original_text_ratio 低于 0.9，给出警告。

八、角色与背景素材

需要读取已有素材配置。

characters.json 示例字段：

[
{
"id": "morita_rina",
"display_name": "森田理奈",
"role": "书店打工学生",
"tags": ["书店", "旧书", "图书馆", "文献", "温和", "安静"],
"sprites": {
"normal": "assets/characters/sprites/01_morita_rina_bookstore_student.png"
}
},
{
"id": "helena_morris",
"display_name": "Helena Morris",
"role": "礼拜堂档案员",
"tags": ["礼拜堂", "档案", "安静", "秩序", "记录"],
"sprites": {
"normal": "assets/characters/sprites/06_helena_morris_chapel_archivist.png"
}
}
]

backgrounds.json 示例字段：

[
{
"id": "library_day",
"name": "白天图书馆",
"path": "assets/backgrounds/library_day.png",
"tags": ["图书馆", "书", "借阅", "资料", "白天", "安静"]
},
{
"id": "classroom_day",
"name": "白天教室",
"path": "assets/backgrounds/classroom_day.png",
"tags": ["教室", "黑板", "上课", "课堂", "白天"]
},
{
"id": "rainy_classroom_evening",
"name": "雨夜教室",
"path": "assets/backgrounds/rainy_classroom_evening.png",
"tags": ["教室", "雨", "夜晚", "窗", "安静"]
}
]

scenarios.json 示例字段：

[
{
"id": "classroom",
"name": "上课模式",
"description": "把整本书包装成一节持续进行的阅读课。",
"default_background_candidates": ["classroom_day", "classroom_evening", "rainy_classroom_evening"],
"default_character_candidates": ["anna_kohler", "morita_rina", "helena_morris"],
"interlude_style": "像老师或助教一样自然引导，但不要说教。"
},
{
"id": "reading_club",
"name": "读书会模式",
"description": "角色们像读书会成员一样一起读一本书。",
"default_background_candidates": ["library_day", "seminar_room_day", "study_room_day"],
"default_character_candidates": ["morita_rina", "clara_meyer", "anna_kohler"],
"interlude_style": "像普通读书会成员一样轻声讨论，不要过度解释。"
}
]

九、Director Engine 要求

虽然第一版必须有 LLM，但仍然需要本地 Director Engine 兜底：

1. 如果 LLM 只给了章节默认背景和角色，那么句子级角色/表情由本地规则补充。
2. 表情规则：

   * normal：默认
   * smile：文本含“笑、愉快、轻松、安心”
   * thinking：文本含“想、思考、疑惑、沉默、犹豫”
   * serious：文本含“问题、失败、必须、危险、紧张”
   * surprised：文本含“突然、意外、惊讶、没想到”
3. 角色切换不要太频繁：

   * 同一角色至少保持 3 句。
   * 同一背景至少保持 10 句。
4. 如果没有可用角色，默认使用 characters.json 第一名角色。
5. 如果没有可用背景，默认使用 backgrounds.json 第一张背景。

十、UI 要求

主播放界面为 ADV 风格：

1. 背景层：

   * 背景铺满窗口。
   * 支持淡入淡出切换。
2. 角色层：

   * 至少显示一名角色。
   * 第一版支持 center / left / right 三种站位。
   * 支持角色淡入淡出。
3. 文本框层：

   * 底部半透明文本框。
   * 显示 speaker。
   * 显示当前句子。
   * 支持逐字打字机效果。
   * 点击或按 Space 可以跳过打字动画或进入下一句。
4. UI 层：

   * 当前章节名
   * 当前进度
   * 原文章句数 / LLM 插入句数
   * 上一句
   * 下一句
   * 回退三句
   * 收藏当前句
   * 设置
5. 快捷键：

   * Space：下一句 / 跳过打字动画
   * Left：上一句
   * R：回退三句
   * S：收藏当前句
   * Esc：设置菜单

十一、导入与剧本生成 UI

需要一个 Import Wizard：

页面 1：选择文件
页面 2：解析结果预览
页面 3：选择阅读情境
页面 4：配置 LLM
页面 5：生成剧本进度
页面 6：剧本预览与开始阅读

剧本预览需要显示：

* 书名
* 章节数量
* 原文章句数
* LLM 插入节点数
* 原文占比
* 使用的情境
* 每章默认背景和默认角色
* 前 20 个播放节点

十二、数据库要求

SQLite 至少保存：

books 表：

* id
* title
* source_path
* source_type
* created_at
* scenario
* script_path
* original_sentence_count
* llm_generated_node_count
* original_text_ratio

reading_progress 表：

* book_id
* chapter_id
* node_index
* updated_at

favorites 表：

* book_id
* node_id
* text
* note
* created_at

settings 表：

* key
* value

十三、LLM Prompt Builder

实现 reader/llm_prompt_builder.py。

它要构造稳定的系统提示词和用户提示词。

LLM 系统提示词大意：

你是一个视觉小说阅读器的剧本导演。你的任务不是改写书籍，而是根据用户选择的阅读情境，为电子书生成少量开场、章节引入、过场和结束语，并为每章指定背景、角色、氛围和演出信息。你必须尽量少生成额外文本，绝大多数阅读内容来自原书。你只能输出严格 JSON，不能输出 Markdown，不能解释。

用户提示词应包含：

* 书名
* 用户选择的 scenario
* scenario 说明
* 可用角色列表
* 可用背景列表
* 章节列表
* 每章摘录
* 原文保护要求
* JSON schema

十四、错误处理

必须处理以下错误：

1. 文件读取失败。
2. EPUB 解析失败。
3. MOBI 转换失败。
4. 没有安装 ebook-convert。
5. LLM API Key 缺失。
6. LLM 请求超时。
7. LLM 返回非 JSON。
8. LLM 返回 JSON schema 不符合要求。
9. 图片素材路径不存在。
10. reading_script.json 生成失败。

所有错误都要在 UI 中给出人能看懂的提示，同时写入日志。

十五、测试样例

提供 samples/sample_book.txt，内容为原创短篇，至少包含：

* 3 个章节
* 图书馆场景
* 教室场景
* 雨夜场景
* 若干普通叙述句
* 若干对话句

提供测试用例：

1. 导入 txt 成功。
2. 拆分章节成功。
3. 拆分句子成功。
4. 选择 reading_club 后生成剧本成功。
5. original_text_ratio >= 0.9。
6. reading_script.json 中 original_text 不被改写。
7. 播放界面能逐句推进。
8. 关闭后重新打开能恢复进度。

十六、README 要求

README.md 必须包含：

1. 项目简介。
2. 安装依赖。
3. 如何配置 LLM API。
4. 如何安装 Calibre 以支持 mobi。
5. 如何运行。
6. 如何导入书籍。
7. 如何选择阅读情境。
8. 项目目录结构。
9. 常见错误说明。
10. 注意：不支持绕过 DRM，只支持用户自己拥有的无 DRM 电子书。

请直接生成完整可运行的第一版 MVP 代码。