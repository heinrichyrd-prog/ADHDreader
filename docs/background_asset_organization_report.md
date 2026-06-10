# 背景素材整理报告

## 概览

- 加载配置: 6 个
- 有效配置: 6 个
- 成功移动: 6 个
- 移动失败: 0 个
- 缺失源文件: 0 个
- 重复目标路径: 0 个

## 成功移动的文件

- library_day (白天图书馆): `D:\Code\python\ADHDreader` -> `D:\Code\python\ADHDreader\assets\backgrounds\library_day.png`
- classroom_day (白天教室): `D:\Code\python\ADHDreader` -> `D:\Code\python\ADHDreader\assets\backgrounds\classroom_day.png`
- classroom_evening (傍晚教室): `D:\Code\python\ADHDreader` -> `D:\Code\python\ADHDreader\assets\backgrounds\classroom_evening.png`
- dorm_night (宿舍夜读): `D:\Code\python\ADHDreader` -> `D:\Code\python\ADHDreader\assets\backgrounds\dorm_night.png`
- study_room_day (自习室): `D:\Code\python\ADHDreader` -> `D:\Code\python\ADHDreader\assets\backgrounds\study_room_day.png`
- seminar_room_day (研讨室): `D:\Code\python\ADHDreader` -> `D:\Code\python\ADHDreader\assets\backgrounds\seminar_room_day.png`

## 移动失败的文件

- 无

## 缺失的源文件

- 无

## 重复的目标路径

- 无

## 配置文件更新

- `assets/metadata/backgrounds.json`: 已将移动文件的source_path字段更新为空字符串
- `assets/metadata/asset_manifest.json`: 已从unused_png_files_in_root列表中移除已移动的文件

## 运行方式

```powershell
py -3.12 scripts/move_background_assets.py
```
