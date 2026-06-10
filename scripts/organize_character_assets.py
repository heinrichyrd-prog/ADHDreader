from __future__ import annotations

import json
import re
import shutil
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image


DOC_PATH = Path("magic_school_character_assets.md")
ASSETS_DIR = Path("assets")
SPRITES_DIR = ASSETS_DIR / "characters" / "sprites"
METADATA_DIR = ASSETS_DIR / "metadata"
REPORT_PATH = Path("docs") / "asset_organization_report.md"

LOCAL_SOURCE_MAP = {
    "01": "f3cb6c86-3e3e-484f-b965-a48973b0fcc4.png",
    "02": "57e89111-33bd-483d-9c81-7da83ddc734f.png",
    "03": "95124b78-7138-405e-a104-416bfa0047ad.png",
    "04": "73923813-9ee7-432b-88a4-4547db134b85.png",
    "05": "dbf808d1-bebb-4b3a-8d09-2cab83df46ee.png",
    "06": "58ca9690-d810-42ae-9a17-c310ad506163.png",
    "07": "5bd85f9b-e312-4ae1-aaeb-7fde54ec32f4.png",
    "08": "f17bb3d1-e949-418f-a25b-931c33d179a8.png",
}

CHARACTER_SUMMARIES = {
    "01": {
        "appearance_summary": "深棕色长发，细框眼镜，米色衬衫配草绿色针织开衫和深色长裙，常抱着旧书。",
        "personality_summary": "温和认真，不张扬但可靠，熟悉旧教材、书目版本和校内传闻。",
        "daily_life_summary": "在白橡旧书店打工，常帮同学查资料，也会整理二手教材和旧版书籍。",
    },
    "02": {
        "appearance_summary": "栗棕色中长发，琥珀色眼睛，白色立领衬衫、酒红长裙和黑色长外套。",
        "personality_summary": "看起来严肃，其实只是习惯先想清楚再开口，偏爱稳定实用的小咒式。",
        "daily_life_summary": "常处理修补旧灯、整理书签和讲义排序这类校园日常魔法工作。",
    },
    "03": {
        "appearance_summary": "银白短发、浅蓝眼睛，白色高领衫搭配深蓝长外套、黑色短裙和长靴。",
        "personality_summary": "清冷整洁，不主动凑热闹，但回答问题时很耐心。",
        "daily_life_summary": "每周去天文塔记录月相，也会帮老师校对历法表，常在夜晚靠窗读书。",
    },
    "04": {
        "appearance_summary": "很长的黑发带紫调，红紫色眼睛，深色外套、白色高领衬衫、蝴蝶结和长裙，背着棕色书包。",
        "personality_summary": "外表有距离感，实际只是慢热，擅长在安静场所处理档案与资料。",
        "daily_life_summary": "负责旧档案室的借阅记录、校报剪报和毕业论文归档编号。",
    },
    "05": {
        "appearance_summary": "柔软金色短卷发，淡红眼睛，白色高领上衣、小斗篷、深紫长裙和黑色短靴。",
        "personality_summary": "开朗但不吵闹，常用轻松语气化解尴尬。",
        "daily_life_summary": "来自交流项目，喜欢甜点、旧地图和夜间散步，也常组织宿舍茶会。",
    },
    "06": {
        "appearance_summary": "深蓝短发，细框眼镜，深蓝修女风长裙、白色领口、深色外套和手套。",
        "personality_summary": "冷静负责，很可靠，做事有条理但不严厉。",
        "daily_life_summary": "整理礼拜堂旧唱诗本、仪式记录和捐赠书籍，也会开放安静小房间供学生自习。",
    },
    "07": {
        "appearance_summary": "灰棕色长发，圆形眼镜，白衬衫、黑色外套和长裙，常带皮质书包与旧书。",
        "personality_summary": "说话慢，先听完再给出具体建议，对引用格式和借阅记录很认真。",
        "daily_life_summary": "在图书馆和旧档案室之间往返，协助教授整理校史资料，也会提供书籍修复建议。",
    },
    "08": {
        "appearance_summary": "银灰长发、紫蓝色眼睛，黑色与深青色相间长外套、短裙、长靴和宝石饰品。",
        "personality_summary": "看起来疏离，实际很照顾新生，偏爱安静的夜晚。",
        "daily_life_summary": "协助维护夜间实践场地，记录异常情况并提醒学生归位练习器材。",
    },
}


@dataclass
class CharacterSpec:
    character_no: str
    character_id: str
    display_name_cn: str
    display_name_en_or_romaji: str
    role: str
    documented_source_path: str
    target_filename: str
    appearance_summary: str
    personality_summary: str
    daily_life_summary: str


@dataclass
class TransparencyCheckResult:
    has_alpha_channel: bool
    is_suspected_fake_transparency: bool
    reason: str


def parse_name_parts(raw_name: str) -> tuple[str, str]:
    if " / " in raw_name:
        cn, en = raw_name.split(" / ", 1)
        return cn.strip(), en.strip()
    return raw_name.strip(), raw_name.strip()


def normalize_ascii_slug(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "_", ascii_text.lower()).strip("_")
    return slug


def load_character_specs(doc_path: Path) -> list[CharacterSpec]:
    text = doc_path.read_text(encoding="utf-8")
    table_match = re.search(
        r"## 二、角色素材清单与建议命名\s+(?P<table>\|.*?)(?:\n---)",
        text,
        re.S,
    )
    if not table_match:
        raise ValueError(f"Could not find character asset table in {doc_path}")

    specs: list[CharacterSpec] = []
    for line in table_match.group("table").splitlines():
        stripped = line.strip()
        if not stripped.startswith("|") or stripped.startswith("|---"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if len(cells) != 5 or cells[0] == "编号":
            continue
        character_no, raw_name, role, documented_source_path, target_filename = cells
        display_name_cn, display_name_en_or_romaji = parse_name_parts(raw_name)
        summaries = CHARACTER_SUMMARIES[character_no]
        specs.append(
            CharacterSpec(
                character_no=character_no,
                character_id=normalize_ascii_slug(display_name_en_or_romaji),
                display_name_cn=display_name_cn,
                display_name_en_or_romaji=display_name_en_or_romaji,
                role=role,
                documented_source_path=documented_source_path.strip("`"),
                target_filename=target_filename.strip("`"),
                appearance_summary=summaries["appearance_summary"],
                personality_summary=summaries["personality_summary"],
                daily_life_summary=summaries["daily_life_summary"],
            )
        )
    return specs


def detect_fake_transparent_background(image_path: Path) -> TransparencyCheckResult:
    with Image.open(image_path) as image:
        has_alpha = "A" in image.getbands()
        if has_alpha:
            return TransparencyCheckResult(
                has_alpha_channel=True,
                is_suspected_fake_transparency=False,
                reason="Image contains an alpha channel.",
            )

        rgb = image.convert("RGB")
        width, height = rgb.size
        if width == 0 or height == 0:
            return TransparencyCheckResult(False, False, "Image is empty.")

        sample_points = [
            (0, 0),
            (max(width - 1, 0), 0),
            (0, max(height - 1, 0)),
            (max(width - 1, 0), max(height - 1, 0)),
            (width // 2, 0),
            (0, height // 2),
        ]
        colors = [rgb.getpixel(point) for point in sample_points]
        unique_colors = {tuple(color) for color in colors}
        light_neutral_count = sum(
            1
            for r, g, b in unique_colors
            if max(r, g, b) >= 220 and abs(r - g) <= 8 and abs(g - b) <= 8
        )
        is_checker_like = len(unique_colors) >= 2 and light_neutral_count >= 2
        if is_checker_like:
            return TransparencyCheckResult(
                has_alpha_channel=False,
                is_suspected_fake_transparency=True,
                reason="No alpha channel detected and the background contains light neutral checkerboard-like colors.",
            )
        return TransparencyCheckResult(
            has_alpha_channel=False,
            is_suspected_fake_transparency=False,
            reason="No alpha channel detected, but checkerboard-like background was not confidently detected.",
        )


def ensure_directories(root: Path) -> None:
    (root / SPRITES_DIR).mkdir(parents=True, exist_ok=True)
    (root / METADATA_DIR).mkdir(parents=True, exist_ok=True)
    (root / REPORT_PATH.parent).mkdir(parents=True, exist_ok=True)


def build_character_metadata(spec: CharacterSpec) -> dict[str, Any]:
    return {
        "id": spec.character_id,
        "character_no": spec.character_no,
        "display_name_cn": spec.display_name_cn,
        "display_name_en_or_romaji": spec.display_name_en_or_romaji,
        "role": spec.role,
        "appearance_summary": spec.appearance_summary,
        "personality_summary": spec.personality_summary,
        "daily_life_summary": spec.daily_life_summary,
        "sprite_path": str((SPRITES_DIR / spec.target_filename).as_posix()),
    }


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def organize_assets(root: Path) -> dict[str, Any]:
    ensure_directories(root)
    doc_path = root / DOC_PATH
    specs = load_character_specs(doc_path)

    characters_json: list[dict[str, Any]] = []
    manifest_entries: list[dict[str, Any]] = []
    copied_files: list[str] = []
    missing_sources: list[dict[str, str]] = []
    suspected_fake_transparency: list[dict[str, str]] = []

    for spec in specs:
        source_name = LOCAL_SOURCE_MAP.get(spec.character_no)
        if not source_name:
            missing_sources.append(
                {
                    "character_no": spec.character_no,
                    "character_name": spec.display_name_en_or_romaji,
                    "reason": "No local source file mapping was configured.",
                }
            )
            continue

        source_path = root / source_name
        if not source_path.exists():
            missing_sources.append(
                {
                    "character_no": spec.character_no,
                    "character_name": spec.display_name_en_or_romaji,
                    "expected_source_path": str(source_path),
                }
            )
            continue

        destination_path = root / SPRITES_DIR / spec.target_filename
        shutil.copy2(source_path, destination_path)

        transparency_check = detect_fake_transparent_background(source_path)
        if transparency_check.is_suspected_fake_transparency:
            suspected_fake_transparency.append(
                {
                    "character_no": spec.character_no,
                    "character_name": spec.display_name_en_or_romaji,
                    "file": str(destination_path.as_posix()),
                    "reason": transparency_check.reason,
                }
            )

        characters_json.append(build_character_metadata(spec))
        manifest_entries.append(
            {
                "character_no": spec.character_no,
                "character_id": spec.character_id,
                "character_name": spec.display_name_en_or_romaji,
                "character_name_cn": spec.display_name_cn,
                "purpose": "character_sprite",
                "source_path": str(source_path),
                "documented_source_path": spec.documented_source_path,
                "copied_path": str(destination_path.as_posix()),
                "suspected_fake_transparency": transparency_check.is_suspected_fake_transparency,
            }
        )
        copied_files.append(str(destination_path.as_posix()))

    all_pngs = {path.name for path in root.glob("*.png")}
    used_pngs = set(LOCAL_SOURCE_MAP.values()) | {"_contact_sheet.png"}
    unused_pngs = sorted(all_pngs - used_pngs)

    write_json(root / METADATA_DIR / "characters.json", characters_json)
    write_json(
        root / METADATA_DIR / "asset_manifest.json",
        {
            "copied_assets": manifest_entries,
            "missing_sources": missing_sources,
            "suspected_fake_transparency": suspected_fake_transparency,
            "unused_png_files_in_root": unused_pngs,
        },
    )

    report_lines = [
        "# 角色素材整理报告",
        "",
        "## 概览",
        "",
        f"- 规范来源：`{DOC_PATH.as_posix()}`",
        f"- 成功复制角色立绘：{len(copied_files)} 个",
        f"- 缺失源文件：{len(missing_sources)} 个",
        f"- 疑似假透明背景文件：{len(suspected_fake_transparency)} 个",
        "",
        "## 成功复制的文件",
        "",
    ]
    if copied_files:
        for entry in manifest_entries:
            report_lines.append(
                f"- {entry['character_no']} {entry['character_name_cn']} / {entry['character_name']} -> `{entry['copied_path']}`"
            )
    else:
        report_lines.append("- 无")

    report_lines.extend(["", "## 缺失的文件", ""])
    if missing_sources:
        for item in missing_sources:
            report_lines.append(
                f"- {item['character_no']} {item['character_name']}：`{item.get('expected_source_path', item.get('reason', 'missing'))}`"
            )
    else:
        report_lines.append("- 无")

    report_lines.extend(["", "## 疑似不是透明 PNG 的文件", ""])
    if suspected_fake_transparency:
        for item in suspected_fake_transparency:
            report_lines.append(f"- `{item['file']}`：{item['reason']}")
    else:
        report_lines.append("- 无")

    report_lines.extend(["", "## 角色与文件名对应关系", ""])
    for entry in manifest_entries:
        report_lines.append(
            f"- {entry['character_no']} {entry['character_name_cn']} / {entry['character_name']} -> `{Path(entry['copied_path']).name}`"
        )

    report_lines.extend(["", "## 未纳入本次角色归档的 PNG", ""])
    if unused_pngs:
        for name in unused_pngs:
            report_lines.append(f"- `{name}`")
    else:
        report_lines.append("- 无")

    report_lines.extend(
        [
            "",
            "## 运行方式",
            "",
            "```powershell",
            "py -3.12 scripts/organize_character_assets.py",
            "```",
            "",
        ]
    )
    (root / REPORT_PATH).write_text("\n".join(report_lines), encoding="utf-8")

    return {
        "copied_files": copied_files,
        "missing_sources": missing_sources,
        "suspected_fake_transparency": suspected_fake_transparency,
        "unused_pngs": unused_pngs,
    }


def main() -> None:
    root = Path.cwd()
    result = organize_assets(root)
    print(
        json.dumps(
            {
                "copied_count": len(result["copied_files"]),
                "missing_count": len(result["missing_sources"]),
                "suspected_fake_transparency_count": len(result["suspected_fake_transparency"]),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
