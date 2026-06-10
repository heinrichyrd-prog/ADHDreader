# 背景素材整理实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将根目录下的UUID格式PNG背景文件移动到`assets/backgrounds/`目录，并更新配置文件

**Architecture:** 参考现有`organize_character_assets.py`脚本结构，创建`move_background_assets.py`脚本，实现验证、移动、更新配置和生成报告功能

**Tech Stack:** Python 3.12+, pathlib, shutil, json

---

## 文件结构

- Create: `scripts/move_background_assets.py` - 主要实现脚本
- Modify: `assets/metadata/backgrounds.json` - 更新source_path字段
- Modify: `assets/metadata/asset_manifest.json` - 更新unused_png_files_in_root列表
- Create: `docs/background_asset_organization_report.md` - 生成报告文件

## 任务列表

### Task 1: 创建基础脚本结构

**Files:**
- Create: `scripts/move_background_assets.py`

- [ ] **Step 1: 创建脚本文件并添加基础导入**

```python
from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any
```

- [ ] **Step 2: 添加常量定义**

```python
ASSETS_DIR = Path("assets")
METADATA_DIR = ASSETS_DIR / "metadata"
BACKGROUNDS_JSON = METADATA_DIR / "backgrounds.json"
ASSET_MANIFEST_JSON = METADATA_DIR / "asset_manifest.json"
BACKGROUNDS_DIR = ASSETS_DIR / "backgrounds"
REPORT_PATH = Path("docs") / "background_asset_organization_report.md"
```

- [ ] **Step 3: 添加BackgroundSpec数据类**

```python
@dataclass
class BackgroundSpec:
    id: str
    name: str
    path: str
    source_path: str
    tags: list[str]
```

- [ ] **Step 4: 添加load_background_specs函数**

```python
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
```

- [ ] **Step 5: 添加main函数框架**

```python
def main() -> None:
    root = Path.cwd()
    print("背景素材整理脚本")
    print(f"工作目录: {root}")
```

- [ ] **Step 6: 添加脚本入口点**

```python
if __name__ == "__main__":
    main()
```

- [ ] **Step 7: 运行脚本验证基础结构**

Run: `py -3.12 scripts/move_background_assets.py`
Expected: 显示"背景素材整理脚本"和工作目录路径

### Task 2: 实现文件验证功能

**Files:**
- Modify: `scripts/move_background_assets.py`

- [ ] **Step 1: 添加validate_background_specs函数**

```python
@dataclass
class ValidationResult:
    missing_sources: list[dict[str, str]]
    duplicate_targets: list[dict[str, str]]
    valid_specs: list[BackgroundSpec]

def validate_background_specs(specs: list[BackgroundSpec], root: Path) -> ValidationResult:
    """验证背景配置"""
    missing_sources = []
    duplicate_targets = []
    valid_specs = []
    target_paths = set()
    
    for spec in specs:
        source_path = root / spec.source_path
        if not source_path.exists():
            missing_sources.append({
                "id": spec.id,
                "name": spec.name,
                "expected_source_path": str(source_path),
            })
            continue
        
        target_path = root / spec.path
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
```

- [ ] **Step 2: 在main函数中调用验证**

```python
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
```

- [ ] **Step 3: 运行脚本验证验证功能**

Run: `py -3.12 scripts/move_background_assets.py`
Expected: 显示验证结果，包括缺失的源文件列表

### Task 3: 实现文件移动功能

**Files:**
- Modify: `scripts/move_background_assets.py`

- [ ] **Step 1: 添加move_background_assets函数**

```python
@dataclass
class MoveResult:
    moved_files: list[dict[str, str]]
    failed_moves: list[dict[str, str]]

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
            shutil.move(str(source_path), str(target_path))
            moved_files.append({
                "id": spec.id,
                "name": spec.name,
                "source": str(source_path),
                "target": str(target_path),
            })
            print(f"✓ 已移动: {spec.name} ({spec.source_path} -> {spec.path})")
        except Exception as e:
            failed_moves.append({
                "id": spec.id,
                "name": spec.name,
                "source": str(source_path),
                "target": str(target_path),
                "error": str(e),
            })
            print(f"✗ 移动失败: {spec.name} - {e}")
    
    return MoveResult(moved_files=moved_files, failed_moves=failed_moves)
```

- [ ] **Step 2: 在main函数中添加移动调用**

```python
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
```

- [ ] **Step 3: 运行脚本验证移动功能**

Run: `py -3.12 scripts/move_background_assets.py`
Expected: 文件被移动到assets/backgrounds目录，显示移动结果

### Task 4: 实现配置更新功能

**Files:**
- Modify: `scripts/move_background_assets.py`

- [ ] **Step 1: 添加update_configs函数**

```python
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
    print(f"✓ 已更新 {backgrounds_json_path}")
    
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
        print(f"✓ 已更新 {manifest_path}")
```

- [ ] **Step 2: 在main函数中添加配置更新调用**

```python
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
```

- [ ] **Step 3: 运行脚本验证配置更新**

Run: `py -3.12 scripts/move_background_assets.py`
Expected: 配置文件被更新，source_path字段变为空字符串

### Task 5: 实现报告生成功能

**Files:**
- Modify: `scripts/move_background_assets.py`

- [ ] **Step 1: 添加generate_report函数**

```python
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
    print(f"✓ 已生成报告: {report_path}")
```

- [ ] **Step 2: 在main函数中添加报告生成调用**

```python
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
```

- [ ] **Step 3: 运行脚本验证报告生成**

Run: `py -3.12 scripts/move_background_assets.py`
Expected: 报告文件被生成到docs/background_asset_organization_report.md

### Task 6: 最终测试和验证

**Files:**
- Verify: `scripts/move_background_assets.py`
- Verify: `assets/backgrounds/` 目录
- Verify: `assets/metadata/backgrounds.json`
- Verify: `assets/metadata/asset_manifest.json`
- Verify: `docs/background_asset_organization_report.md`

- [ ] **Step 1: 运行完整脚本**

Run: `py -3.12 scripts/move_background_assets.py`
Expected: 脚本成功执行，显示所有移动和更新结果

- [ ] **Step 2: 验证文件移动**

检查`assets/backgrounds/`目录：
- 应包含5个PNG文件：library_day.png, classroom_day.png, classroom_evening.png, dorm_night.png, study_room_day.png
- 根目录下不应再有这些UUID格式的PNG文件

- [ ] **Step 3: 验证配置更新**

检查`assets/metadata/backgrounds.json`：
- 所有条目的source_path字段应为空字符串

检查`assets/metadata/asset_manifest.json`：
- unused_png_files_in_root列表应为空或不包含已移动的文件

- [ ] **Step 4: 验证报告内容**

检查`docs/background_asset_organization_report.md`：
- 应包含完整的移动记录
- 应显示成功的移动操作
- 应列出配置文件更新信息

- [ ] **Step 5: 提交代码**

```bash
git add scripts/move_background_assets.py docs/superpowers/specs/ docs/superpowers/plans/
git commit -m "feat: add background asset organization script"
```