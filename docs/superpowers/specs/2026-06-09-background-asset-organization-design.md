# 背景素材整理设计文档

## 概述

根据`assets/metadata/backgrounds.json`的配置，将根目录下的UUID格式PNG背景文件移动到`assets/backgrounds/`目录，并更新配置文件。

## 需求分析

### 当前状态
- 根目录下有5个UUID格式的PNG文件需要移动
- `assets/metadata/backgrounds.json`定义了目标文件名和路径
- `assets/metadata/asset_manifest.json`已列出这些未使用的PNG文件

### 目标状态
- 将5个背景文件移动到`assets/backgrounds/`目录
- 文件名从UUID格式重命名为有意义的名称（如`library_day.png`）
- 更新`backgrounds.json`中的`source_path`字段为空字符串
- 更新`asset_manifest.json`中的未使用文件列表

## 设计方案

### 1. 脚本结构

**文件位置**: `scripts/move_background_assets.py`

**参考现有脚本**: `scripts/organize_character_assets.py`的结构和模式

### 2. 核心功能

#### 2.1 验证阶段
- 读取`assets/metadata/backgrounds.json`
- 验证JSON格式正确性
- 检查所有`source_path`文件是否存在
- 验证没有重复的目标路径
- 检查目标目录`assets/backgrounds/`是否存在

#### 2.2 移动阶段
- 备份原始配置文件
- 移动文件并重命名
- 更新`backgrounds.json`中的`source_path`字段为空字符串
- 更新`asset_manifest.json`中的未使用文件列表

#### 2.3 报告阶段
- 生成移动报告到`docs/background_asset_organization_report.md`
- 报告包含：成功移动的文件、缺失的文件、错误信息

### 3. 错误处理

#### 3.1 文件不存在
- 记录缺失的文件，继续处理其他文件
- 在报告中列出所有缺失文件

#### 3.2 移动失败
- 记录错误信息
- 保持原始文件不变
- 继续处理其他文件

#### 3.3 配置文件损坏
- 备份原始配置
- 记录错误信息
- 终止脚本执行

### 4. 日志和报告

#### 4.1 控制台输出
- 显示处理进度
- 显示成功/失败信息
- 显示最终统计

#### 4.2 报告文件
- 生成Markdown格式报告
- 包含详细的移动记录
- 包含错误和警告信息

## 实现细节

### 1. 数据结构

```python
@dataclass
class BackgroundSpec:
    id: str
    name: str
    path: str
    source_path: str
    tags: list[str]
```

### 2. 主要函数

#### 2.1 `load_background_specs()`
- 读取`backgrounds.json`
- 返回`BackgroundSpec`列表

#### 2.2 `validate_background_specs()`
- 验证所有`source_path`文件存在
- 验证没有重复的目标路径
- 返回验证结果

#### 2.3 `move_background_assets()`
- 移动文件并重命名
- 更新配置文件
- 返回移动结果

#### 2.4 `generate_report()`
- 生成Markdown格式报告
- 保存到`docs/background_asset_organization_report.md`

### 3. 配置更新

#### 3.1 `backgrounds.json`更新
```json
{
  "id": "library_day",
  "name": "白天图书馆",
  "path": "assets/backgrounds/library_day.png",
  "source_path": "",  // 更新为空
  "tags": ["图书馆", "书", "借阅", "资料", "白天", "安静"]
}
```

#### 3.2 `asset_manifest.json`更新
- 从`unused_png_files_in_root`列表中移除已移动的文件

## 使用方式

```powershell
# 运行脚本
py -3.12 scripts/move_background_assets.py

# 或使用python命令
python scripts/move_background_assets.py
```

## 测试计划

### 1. 单元测试
- 测试JSON加载和验证
- 测试文件存在性检查
- 测试移动操作

### 2. 集成测试
- 测试完整的移动流程
- 测试错误处理
- 测试报告生成

### 3. 验证步骤
- 检查文件是否正确移动
- 检查配置文件是否正确更新
- 检查报告内容是否准确

## 风险评估

### 1. 数据丢失风险
- **风险**: 移动过程中文件损坏
- **缓解**: 使用`shutil.move()`而非删除+复制

### 2. 配置损坏风险
- **风险**: 更新配置文件时出错
- **缓解**: 备份原始配置文件

### 3. 路径错误风险
- **风险**: 路径分隔符问题
- **缓解**: 使用`pathlib.Path`处理路径

## 后续步骤

1. 实现脚本`scripts/move_background_assets.py`
2. 运行脚本并验证结果
3. 更新相关文档
4. 添加到项目工作流中