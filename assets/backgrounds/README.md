# 背景素材目录

目标背景文件应放在本目录，例如 `library_day.png`、`classroom_day.png`、`dorm_night.png`。

当前 MVP 的 `assets/metadata/backgrounds.json` 已记录 `source_path`，播放器会在本目录目标文件缺失时读取根目录已有背景图作为 fallback。后续可以把这些源图复制到本目录并保持文件名一致。
