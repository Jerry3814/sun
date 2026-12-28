# 更新日志 / Changelog

## v1.2.0 — 2026-12-28

### 新增

- **完全离线的语音输入**：基于 sounddevice + Vosk 中文小模型，输入框实时显示识别文字，停顿约 1.1 秒自动结束，也可手动停止；识别结果先填入输入框，可编辑后再发送。
- **18 枚成就徽章**：新增语音发送、表情表达、暖心关怀、商店收藏、夜间/清晨陪伴等统计与徽章。
- **「我的成就徽章」面板**：展示全部徽章的图标、说明、获得状态与当前进度；解锁时弹出提醒。
- 旧版 v1.0/v1.1 存档自动补齐新统计字段并保留已获得的徽章。

### 其他

- 聊天、问候、表情互动、随机关怀与商店祝福继续由本地 MiniCPM5-1B 通过 llama.cpp 实时生成，多候选择优与质量过滤。
- 仓库整理：源码、旧版原型、打包脚本与界面截图；模型权重与运行时不入库，通过 GitHub Releases 分发。

### English summary

- Added fully offline Mandarin voice input (sounddevice + Vosk).
- Added 18 achievement badges and the "My Achievement Badges" panel with live progress.
- Legacy v1.0/v1.1 save files are upgraded automatically.
- Repository cleanup: source, legacy prototype, packaging scripts and screenshots; large models/runtimes are distributed via GitHub Releases.
