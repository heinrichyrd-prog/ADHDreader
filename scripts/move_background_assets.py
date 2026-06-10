from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ASSETS_DIR = Path("assets")
METADATA_DIR = ASSETS_DIR / "metadata"
BACKGROUNDS_JSON = METADATA_DIR / "backgrounds.json"
ASSET_MANIFEST_JSON = METADATA_DIR / "asset_manifest.json"
BACKGROUNDS_DIR = ASSETS_DIR / "backgrounds"
REPORT_PATH = Path("docs") / "background_asset_organization_report.md"


@dataclass
class BackgroundSpec:
    id: str
    name: str
    path: str
    source_path: str
    tags: list[str]


@dataclass
class ValidationResult:
    missing_sources: list[dict[str, str]]
    duplicate_targets: list[dict[str, str]]
    valid_specs: list[BackgroundSpec]


@dataclass
class MoveResult:
    moved_files: list[dict[str, str]]
    failed_moves: list[dict[str, str]]


def load_background_specs(json_path: Path) -> list[BackgroundSpec]:
    """从JSON文件加载背景配置"""
    data = json.loads(json_path.read_text(encoding="utf-8"))
    return [
        BackgroundSpec(
            id=item["id"],
            name=item["name"],
            path=item["path"],
            source_path=item["source_path"],
            tags=item["tags"],
        )
        for item in data
    ]


def validate_background_specs(specs: list[BackgroundSpec], root: Path) -> ValidationResult:
    """验证背景配置"""
    missing_sources = []
    duplicate_targets = []
    valid_specs = []
    target_paths = set()
    
    for spec in specs:
        source_path = root / spec.source_path
        target_path = root / spec.path
        
        # 如果目标文件已存在，跳过验证，但添加到valid_specs
        if target_path.exists():
            valid_specs.append(spec)
            continue
        
        # 如果源文件不存在，检查是否是因为共享源文件被移动了
        if not source_path.exists():
            # 检查是否有其他配置使用相同的源文件
            source_shared = sum(1 for s in specs if s.source_path == spec.source_path) > 1
            if source_shared:
                # 共享源文件的情况，添加到valid_specs
                valid_specs.append(spec)
            else:
                missing_sources.append({
                    "id": spec.id,
                    "name": spec.name,
                    "expected_source_path": str(source_path),
                })
            continue
        
        if str(target_path) in target_paths:
            duplicate_targets.append({
                "id": spec.id,
                "name": spec.name,
                "target_path": str(target_path),
            })
            continue
        
        target_paths.add(str(target_path))
        valid_specs.append(spec)
    
    return ValidationResult(
        missing_sources=missing_sources,
        duplicate_targets=duplicate_targets,
        valid_specs=valid_specs,
    )


def move_background_assets(specs: list[BackgroundSpec], root: Path) -> MoveResult:
    """移动背景文件并更新配置"""
    moved_files = []
    failed_moves = []
    
    # 确保目标目录存在
    backgrounds_dir = root / BACKGROUNDS_DIR
    backgrounds_dir.mkdir(parents=True, exist_ok=True)
    
    for spec in specs:
        source_path = root / spec.source_path
        target_path = root / spec.path
        
        try:
            # 检查目标文件是否已存在
            if target_path.exists():
                print(f"[SKIP] 目标文件已存在: {spec.name} ({spec.path})")
                moved_files.append({
                    "id": spec.id,
                    "name": spec.name,
                    "source": str(source_path),
                    "target": str(target_path),
                })
                continue
            
            # 检查源文件是否存在
            if not source_path.exists():
                print(f"[SKIP] 源文件不存在: {spec.name} ({spec.source_path})")
                continue
            
            # 检查是否需要复制而不是移动（共享源文件的情况）
            # 如果源文件被多个配置共享，使用复制
            source_shared = sum(1 for s in specs if s.source_path == spec.source_path) > 1
            
            if source_shared:
                shutil.copy2(str(source_path), str(target_path))
                print(f"[OK] 已复制: {spec.name} ({spec.source_path} -> {spec.path})")
            else:
                shutil.move(str(source_path), str(target_path))
                print(f"[OK] 已移动: {spec.name} ({spec.source_path} -> {spec.path})")
            
            moved_files.append({
                "id": spec.id,
                "name": spec.name,
                "source": str(source_path),
                "target": str(target_path),
            })
        except Exception as e:
            failed_moves.append({
                "id": spec.id,
                "name": spec.name,
                "source": str(source_path),
                "target": str(target_path),
                "error": str(e),
            })
            print(f"[FAIL] 移动失败: {spec.name} - {e}")
    
    return MoveResult(moved_files=moved_files, failed_moves=failed_moves)


def generate_report(
    validation: ValidationResult,
    move_result: MoveResult,
    root: Path
) -> None:
    """生成Markdown格式报告"""
    report_lines = [
        "# 背景素材整理报告",
        "",
        "## 概览",
        "",
        f"- 加载配置: {len(validation.valid_specs) + len(validation.missing_sources) + len(validation.duplicate_targets)} 个",
        f"- 有效配置: {len(validation.valid_specs)} 个",
        f"- 成功移动: {len(move_result.moved_files)} 个",
        f"- 移动失败: {len(move_result.failed_moves)} 个",
        f"- 缺失源文件: {len(validation.missing_sources)} 个",
        f"- 重复目标路径: {len(validation.duplicate_targets)} 个",
        "",
        "## 成功移动的文件",
        "",
    ]
    
    if move_result.moved_files:
        for item in move_result.moved_files:
            report_lines.append(
                f"- {item['id']} ({item['name']}): `{item['source']}` -> `{item['target']}`"
            )
    else:
        report_lines.append("- 无")
    
    report_lines.extend(["", "## 移动失败的文件", ""])
    
    if move_result.failed_moves:
        for item in move_result.failed_moves:
            report_lines.append(
                f"- {item['id']} ({item['name']}): {item['error']}"
            )
    else:
        report_lines.append("- 无")
    
    report_lines.extend(["", "## 缺失的源文件", ""])
    
    if validation.missing_sources:
        for item in validation.missing_sources:
            report_lines.append(
                f"- {item['id']} ({item['name']}): `{item['expected_source_path']}`"
            )
    else:
        report_lines.append("- 无")
    
    report_lines.extend(["", "## 重复的目标路径", ""])
    
    if validation.duplicate_targets:
        for item in validation.duplicate_targets:
            report_lines.append(
                f"- {item['id']} ({item['name']}): `{item['target_path']}`"
            )
    else:
        report_lines.append("- 无")
    
    report_lines.extend([
        "",
        "## 配置文件更新",
        "",
        "- `assets/metadata/backgrounds.json`: 已将移动文件的source_path字段更新为空字符串",
        "- `assets/metadata/asset_manifest.json`: 已从unused_png_files_in_root列表中移除已移动的文件",
        "",
        "## 运行方式",
        "",
        "```powershell",
        "py -3.12 scripts/move_background_assets.py",
        "```",
        "",
    ])
    
    # 确保报告目录存在
    report_path = root / REPORT_PATH
    report_path.parent.mkdir(parents=True, exist_ok=True)
    
    # 写入报告文件
    report_path.write_text("\n".join(report_lines), encoding="utf-8")
    print(f"已生成报告: {report_path}")


def update_configs(moved_files: list[dict[str, str]], root: Path) -> None:
    """更新配置文件"""
    # 更新backgrounds.json
    backgrounds_json_path = root / BACKGROUNDS_JSON
    backgrounds_data = json.loads(backgrounds_json_path.read_text(encoding="utf-8"))
    
    # 创建已移动文件的映射
    moved_map = {item["id"]: item for item in moved_files}
    
    # 更新source_path字段
    for item in backgrounds_data:
        if item["id"] in moved_map:
            item["source_path"] = ""
    
    # 写回配置文件
    backgrounds_json_path.write_text(
        json.dumps(backgrounds_data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8"
    )
    print(f"[OK] 已更新 {backgrounds_json_path}")
    
    # 更新asset_manifest.json
    manifest_path = root / ASSET_MANIFEST_JSON
    if manifest_path.exists():
        manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
        
        # 获取已移动的文件名
        moved_filenames = {Path(item["source"]).name for item in moved_files}
        
        # 从unused_png_files_in_root中移除
        if "unused_png_files_in_root" in manifest_data:
            manifest_data["unused_png_files_in_root"] = [
                filename for filename in manifest_data["unused_png_files_in_root"]
                if filename not in moved_filenames
            ]
        
        # 写回配置文件
        manifest_path.write_text(
            json.dumps(manifest_data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8"
        )
        print(f"[OK] 已更新 {manifest_path}")


def main() -> None:
    root = Path.cwd()
    print("背景素材整理脚本")
    print(f"工作目录: {root}")
    
    # 加载配置
    specs = load_background_specs(root / BACKGROUNDS_JSON)
    print(f"加载了 {len(specs)} 个背景配置")
    
    # 验证配置
    validation = validate_background_specs(specs, root)
    print(f"验证结果:")
    print(f"  - 缺失源文件: {len(validation.missing_sources)} 个")
    print(f"  - 重复目标路径: {len(validation.duplicate_targets)} 个")
    print(f"  - 有效配置: {len(validation.valid_specs)} 个")
    
    if validation.missing_sources:
        print("\n缺失的源文件:")
        for item in validation.missing_sources:
            print(f"  - {item['id']} ({item['name']}): {item['expected_source_path']}")
    
    if validation.duplicate_targets:
        print("\n重复的目标路径:")
        for item in validation.duplicate_targets:
            print(f"  - {item['id']} ({item['name']}): {item['target_path']}")
    
    # 移动文件
    print("\n开始移动文件...")
    move_result = move_background_assets(validation.valid_specs, root)
    
    print(f"\n移动结果:")
    print(f"  - 成功移动: {len(move_result.moved_files)} 个")
    print(f"  - 移动失败: {len(move_result.failed_moves)} 个")
    
    # 更新配置
    if move_result.moved_files:
        print("\n更新配置文件...")
        update_configs(move_result.moved_files, root)
    
    # 生成报告
    print("\n生成报告...")
    generate_report(validation, move_result, root)
    
    print("\n背景素材整理完成!")


if __name__ == "__main__":
    main()
