# ADHD Reader — LLM 驱动的 ADV 风格电子书阅读器

桌面端视觉小说 / ADV 风格电子书阅读器。用户导入 `.txt`、`.epub` 或 `.mobi` 电子书后，软件解析章节和句子，在导入阶段调用 OpenAI-compatible LLM 生成 ADV 阅读剧本（`reading_script.json`）。正式阅读时只播放本地剧本，不实时调用 LLM。

![License](https://img.shields.io/badge/license-MIT-blue)

## 安装依赖

Python 3.11+，推荐 3.12：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## 配置 LLM API

```powershell
Copy-Item config\llm_config.example.json config\llm_config.json
```

编辑 `config/llm_config.json`，填入 API Key：

```json
{
  "base_url": "https://api.openai.com/v1",
  "api_key": "你的 API Key",
  "model": "gpt-4.1-mini",
  "temperature": 0.4,
  "max_tokens": 6000,
  "timeout": 120,
  "enable_llm": true
}
```

未配置 API Key 时仍可解析和预览书籍，也可打开内置 sample 脚本。

## 安装 Calibre（MOBI 支持）

`.mobi` 依赖 Calibre 的 `ebook-convert`：

```powershell
ebook-convert --version
```

若提示找不到命令，将 Calibre 安装目录加入 PATH。

## 运行

```powershell
py -3.12 main.py
```

首次启动自动注册 `data/scripts/sample_book/reading_script.json` 到书库，双击即可进入 ADV 播放界面。

## 导入书籍

1. 点击「导入书籍」
2. 选择 `.txt` / `.epub` / `.mobi`
3. 预览解析结果（书名、章节数、前 20 句）
4. 选择阅读情境
5. 确认 LLM 配置
6. LLM 后台生成剧本（不冻结 UI，支持取消）
7. 剧本预览页面可手动编辑 JSON
8. 点击完成，自动加入书库

## 阅读情境

| ID | 名称 | 说明 |
|----|------|------|
| `classroom` | 上课模式 | 角色像老师/助教带读 |
| `reading_club` | 读书会模式 | 角色们像读书会成员讨论 |
| `library_companion` | 图书馆陪读 | 安静陪读，插入台词更少 |
| `dorm_night_reading` | 宿舍夜读 | 夜晚安静氛围 |
| `free_mode` | 自由陪读 | 只根据文本选择背景和角色 |

情境配置位于 `assets/metadata/scenarios.json`。

## 角色与背景素材

角色立绘位于 `assets/characters/sprites/`，元数据位于 `assets/metadata/characters.json`。

背景元数据位于 `assets/metadata/backgrounds.json`。

## 播放操作

### 键盘

| 按键 | 操作 |
|------|------|
| `Space` / `Enter` | 下一句 / 跳过打字动画 |
| `←` | 上一句 |
| `→` | 下一句 |
| `R` | 回退三句 |
| `S` | 收藏当前句 |
| `Esc` | 打开设置 |

### 鼠标

| 操作 | 行为 |
|------|------|
| 左键点击画面 | 下一句 / 跳过动画 |
| 滚轮向上 | 上一句 |
| 滚轮向下 | 下一句 |

## 存档与读档

右键书库中的书籍 → 存档 / 读档。提供 10 个存档槽位，每个槽位保存当前章节和进度。关闭后重新打开可恢复上次阅读位置。

## 章节导航

顶部「章节 ▾」按钮显示全部章节列表，点击跳转到任意章节。点击「章节信息」按钮展开侧边面板，显示当前章节概述和 LLM 生成的情节提示。

## 角色聊天

文本框底部的输入栏支持向当前角色提问。输入问题后按 Enter 或点击发送，后台 LLM 以当前角色的身份和口吻回答（不修改剧本，纯对话）。

## 项目结构

```text
adv_reader/
  reader/
    import_pipeline.py      # 导入流水线
    ebook_parser.py          # EPUB/TXT/MOBI 解析
    sentence_splitter.py     # 句子拆分
    chapter_detector.py      # 章节检测（标题正则 + TOC 辅助）
    llm_client.py            # OpenAI-compatible 客户端
    llm_prompt_builder.py    # LLM 提示词构建
    script_generator.py      # reading_script.json 生成
    director_engine.py       # 本地演出引擎（表情/站位）
    asset_registry.py        # 素材注册表
    database.py              # SQLite 数据库
    models.py                # 数据模型
  ui/
    main_window.py           # 主窗口 + 书库
    import_wizard.py         # 导入向导（6 页）
    adv_player.py            # ADV 播放器
    settings_dialog.py       # 设置对话框
    styles.qss               # Qt 样式表
assets/
  backgrounds/               # 背景图片
  characters/sprites/        # 角色立绘（透明 PNG）
  metadata/                  # characters.json / backgrounds.json / scenarios.json
config/
  app_config.json
  llm_config.example.json
data/                        # 运行时数据（gitignore）
samples/                     # 样例书籍
docs/                        # 设计文档
tests/                       # 测试用例
scripts/                     # 素材整理脚本
```

## 懒加载

长篇书籍的 `reading_script.json` 可达数 MB。导入时自动生成 `index.json` + 每章独立 `chapter_*.json` 文件。打开书籍时只加载索引和第一章，后续章节在后台逐章预加载，首句几乎瞬间显示。

## 分章策略

EPUB 解析综合利用 ebooklib 的 TOC（目录）和 spine（阅读顺序）信息：
- 通过逻辑 TOC 确定章节边界，跳过目录页/版权页等非正文内容
- 章节标题通过正则（`第X章` / `Chapter X`）检测
- 无明确标题的书籍自动按 ~200 句/章分割
- 纯中文书名使用 MD5 生成唯一 ID，避免不同书籍互相覆盖

## 原文保护

导入后保存 `original_sentences.json`。`reading_script.json` 中所有 `original_text` 节点与原文逐句一致。LLM 只负责少量引入、过场、结尾和演出标签，默认原文占比 ≥ 90%。

## 常见问题

| 问题 | 解决 |
|------|------|
| EPUB 解析失败 | `pip install ebooklib beautifulsoup4` |
| MOBI 转换失败 | 安装 Calibre，确认 `ebook-convert` 在 PATH |
| LLM API Key 缺失 | 在设置中配置，或复制 `llm_config.example.json` |
| LLM 请求超时 | 增大 `timeout`，检查网络 |
| LLM 返回非 JSON | 降低 temperature 或更换模型 |
| 图片素材路径不存在 | 播放器记录日志到 `data/app.log`，继续播放文本 |

## DRM 注意

本项目不支持也不允许绕过 DRM。`.mobi` 支持仅面向用户自己拥有的无 DRM 文件，通过 Calibre 转换为可解析格式。

## License

MIT
