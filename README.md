# 喜悦关怀 · 成就版（Happiness）

简体中文 | [English](README.en.md)

[![Release](https://img.shields.io/badge/release-v1.2.0-orange)](https://github.com/Jerry3814/sun/releases/latest)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%2B%20x64-1f6feb)](#下载与运行)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue)](#从源码运行)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

> 一个完全离线、本地运行的 AI 关怀聊天桌面应用。会认真听你说话的多多，陪你聊开心的事，也陪你度过难过的时候。

所有机器人回复——聊天、开场问候、表情互动回应、随机关怀、商店兑换后的祝福——都由本地 **MiniCPM5-1B**（`Q4_K_M` GGUF 量化，约 656 MiB）通过 llama.cpp 在本机 CPU 上**实时生成**，代码里不保存固定回复话术。语音输入使用 **Vosk** 中文小模型**完全离线**识别。整个程序不需要联网，也不会上传聊天内容或音频。

![聊天界面](docs/screenshots/04_chat_full.png)

## ✨ 特性

- 💬 **本地生成对话**：每次生成多个候选，自动过滤明显的复读、客服腔、跑偏与角色错误，再挑选更自然的一条；同时结合最近几轮对话上下文。
- 🎤 **完全离线语音输入**：点击「🎤 语音输入」对着麦克风说普通话，输入框实时显示识别结果；停顿约 1.1 秒自动结束，也可再次点击停止。结果先填入输入框，可修改后再发送。
- 😊 **情绪与意图感知**：轻量关键词判断意图（问候、难过、疲惫、感谢、提问、自报身份……），据此调整喜悦指数，并给模型追加本轮提示，让回复先接住情绪。
- 🏅 **18 枚成就徽章**：聊天成长、喜悦心情、连续互动、深夜/早安陪伴、金币、语音输入、表情表达、暖心关怀、商店收藏九大类；「我的成就徽章」面板展示全部徽章与当前进度，解锁时弹出提醒。
- 🎁 **表情互动与随机关怀**：5 种心情表情、随机关怀按钮，均由模型现场生成回应。
- 🛒 **喜悦商店**：8 种小礼物（10–100 金币）可兑换，提升喜悦指数，并触发全屏庆祝特效与模型现场祝福。
- 💾 **本地持久化**：昵称、心情、喜悦指数、金币、徽章、已兑换礼物全部保存在本机；兼容旧版 v1.0/v1.1 存档，自动补齐新字段。
- 🔒 **隐私友好**：对话模型服务只监听 `127.0.0.1` 的随机端口，随程序退出自动关闭；无遥测、无云端请求。

## 🖼️ 界面预览

| 欢迎 / 首次设置 | 离线语音输入 |
| --- | --- |
| <img src="docs/screenshots/01_welcome.png" width="420"> | <img src="docs/screenshots/02_voice_input.png" width="420"> |
| 语音输入后的聊天 | 喜悦商店 |
| <img src="docs/screenshots/03_chat_after_voice.png" width="420"> | <img src="docs/screenshots/05_shop.png" width="420"> |
| 兑换庆祝特效 | 我的成就徽章 |
| <img src="docs/screenshots/06_celebration.png" width="420"> | <img src="docs/screenshots/07_achievements.png" width="420"> |

更多截图见 [docs/screenshots](docs/screenshots)。

## 📥 下载与运行

前往 [Releases](https://github.com/Jerry3814/sun/releases/latest) 下载 **`Happiness-1.2.0-win64-portable.zip`**（约 757 MiB），解压后双击 `Happiness.exe` 即可，无需安装其他依赖。

- 系统要求：Windows 10 / 11 x64；纯 CPU 推理，无需独立显卡；首次启动会先加载模型，约几秒。
- 压缩包内已包含 Python 运行时、PyQt5、Vosk、sounddevice、MiniCPM5-1B 模型、Vosk 中文语音模型以及 llama.cpp 运行时。
- 校验下载文件（PowerShell）：

  ```powershell
  Get-FileHash .\Happiness-1.2.0-win64-portable.zip -Algorithm SHA256
  ```

  期望值见对应 Release 说明。

首次启动会先加载模型，填写昵称、当前心情、来源后点击「开始喜悦之旅」。之后每次启动会自动读取上次的存档。详细玩法见 [使用说明.txt](packaging/使用说明.txt)。

## 🚀 从源码运行

需要 Windows x64 与 Python 3.9+（推荐 3.9–3.11，与发布版一致）：

```powershell
git clone https://github.com/Jerry3814/sun.git
cd sun
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

还需要三类本地资源（不在 Git 仓库中）：

1. `assets/MiniCPM5-1B-Q4_K_M.gguf` —— 对话模型；
2. `assets/vosk-model-small-cn-0.22/` —— Vosk 中文语音模型；
3. `runtime/llama/llama-server.exe` 及同目录 DLL —— llama.cpp 运行时。

最省事的方式：下载 Release 里的便携版并解压，把其中的 `assets\` 与 `runtime\` 复制到源码根目录。详细目录结构见 [assets/README.md](assets/README.md)。也支持用环境变量覆盖路径，例如 `HAPPINESS_MODEL_PATH`、`HAPPINESS_LLAMA_DIR`、`HAPPINESS_VOSK_MODEL`。

然后启动：

```powershell
python happiness_gui.py
```

**自检模式**（用于验证模型链路，不会弹欢迎框）：

```powershell
python happiness_gui.py --self-test selftest.json
```

会实际走一遍「问候 → 聊天 → 商店兑换祝福」并把结果写入 `selftest.json`。

**旧版 Flask 网页原型**（历史版本，见 [legacy/README.md](legacy/README.md)）：

```powershell
pip install -r requirements-legacy.txt
python legacy\flask_web_app.py     # 浏览器打开 http://127.0.0.1:5000
```

## 🎮 玩法与数值

| 行为 | 喜悦指数 | 金币 |
| --- | --- | --- |
| 发送一条消息（模型成功回复后） | 按意图判断：难过 −3~−8、疲惫/压力 −1~−4，其他 0 | +2 |
| 表情互动 😍 🥳 😊 🙂 😌 | 直接设为 95 / 85 / 78 / 65 / 50 | +1 |
| 随机关怀 🎁 | — | +1 |
| 商店兑换礼物 | +5 ~ +55（上限 100） | 扣除 10 ~ 100 |
| 连续互动（30 秒窗口内再次互动） | 连续次数 +1 | — |

### 18 枚成就徽章

<details>
<summary>展开查看全部徽章</summary>

- 🌱 **初次分享**：发送 1 条消息
- 💬 **话匣子**：发送 10 条消息
- 🗣️ **话匣子大师**：发送 50 条消息
- 🌟 **喜悦达人**：喜悦指数达到 90
- 🏆 **喜悦满格**：喜悦指数达到 100
- 🔥 **连续喜悦**：连续互动 3 次
- ⚡ **热情如火**：连续互动 7 次
- 🌙 **深夜陪伴**：在 22 点至次日 5 点间发送消息
- 🌅 **早安问候**：在 5 点至 8 点间发送消息
- 🪙 **金币小富翁**：持有 50 金币
- 🎤 **初次发声**：用语音输入发送 1 条消息
- 🎙️ **语音达人**：用语音输入发送 10 条消息
- 😊 **心情表达**：完成 1 次表情互动
- 🌈 **表情全才**：使用过全部 5 种表情
- 🎁 **暖心初遇**：使用 1 次随机关怀
- 💝 **暖心常客**：使用 5 次随机关怀
- 🛍️ **初次兑换**：在商店兑换第 1 件礼物
- 🎒 **礼物收藏家**：拥有 5 种不同的礼物

</details>

## 🧱 项目结构

```text
.
├── happiness_gui.py          主程序：PyQt5 界面、状态与玩法逻辑、自检入口
├── minicpm_engine.py         本地对话引擎：启停 llama-server、提示词、候选采样与过滤
├── voice_input.py            离线语音输入：sounddevice 采集 + Vosk 识别
├── happiness.ico             应用图标
├── assets/                   模型权重放置位置（大文件不入库，见 assets/README.md）
├── runtime/                   llama.cpp 运行时放置位置（不入库）
├── packaging/
│   ├── installer.iss         Inno Setup 6 安装包脚本
│   └── 使用说明.txt           面向用户的详细说明书
├── legacy/                   旧版 Flask 网页原型 + Daughter 诗词小模型
├── docs/
│   ├── ARCHITECTURE.md       开发向架构与实现说明
│   └── screenshots/          界面截图
├── requirements.txt          桌面版依赖
├── requirements-legacy.txt   旧版原型依赖
├── CHANGELOG.md
└── LICENSE                   MIT
```

### 架构一览

```text
happiness_gui.py
   ├─▶ ModelWorker (QThread 串行队列) ─▶ minicpm_engine.py
   │                                        │ HTTP /v1/chat/completions
   │                                        ▼
   │                               llama-server.exe（仅 127.0.0.1:随机端口）
   │                                        │ 加载 MiniCPM5-1B-Q4_K_M.gguf（CPU）
   ├─▶ voice_input.py ─▶ sounddevice + Vosk（本地离线识别）
   └─▶ %APPDATA%\Happiness\state.json（原子写入）
```

- 界面线程只做展示与调度，模型推理全部在 `ModelWorker` 后台线程串行执行，界面不卡顿。
- 每条回复生成多个候选（默认 3 个，必要时最多 5 个），通过硬拒绝词表、复读检测、客服腔扣分、意图相关加减分等启发式规则选出更自然的一条。
- 推理服务启动时用随机空闲端口并绑定 `127.0.0.1`，程序退出时通过 Windows Job Object 保证子进程一并结束。

更详细的实现说明见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。

## 💾 数据与隐私

- 存档：`%APPDATA%\Happiness\state.json`
- 模型服务日志：`%APPDATA%\Happiness\llama_server.log`
- 错误日志：`%APPDATA%\Happiness\error.log`
- 可用 `HAPPINESS_STATE_DIR` 指定其他存档目录。
- 安装版卸载程序不会删除存档与日志；如需彻底清除个人数据，请手动删除 `%APPDATA%\Happiness` 文件夹。
- 运行期不会发起外部网络请求；推理服务只监听本机回环地址。语音识别与对话推理全部在本机完成。

> ⚠️ 本项目是情感陪伴与自娱自乐的小工具，**不能替代专业的心理咨询、医疗诊断或治疗**。如果你正经历严重的情绪困扰，请及时联系专业机构或身边的人。

## 🛠️ 构建与打包

发布版采用 **PyInstaller onedir** 形式：`Happiness.exe` + `_internal/` 依赖目录，模型权重与 llama.cpp 运行时放在 exe 同级的 `assets/` 与 `runtime/llama/`。仓库内提供了 [Inno Setup 脚本](packaging/installer.iss)，可在准备好的构建目录上生成安装程序：

```text
ISCC.exe /DSourceDir="..\release\Happiness" /DOutputDir="..\release" packaging\installer.iss
```

> 说明：PyInstaller 的构建配置没有随原始源码一并保留；如需从源码复现便携包，请按上表目录结构以 onedir 模式打包，并带上 `assets/`、`runtime/llama/`、`happiness.ico`、`使用说明.txt`。发布产物（模型权重、运行时、压缩包）统一通过 GitHub Releases 分发，不进入 Git 历史。

## ❓ 常见问题

- **启动提示找不到模型 / 运行时**：确认 `assets/MiniCPM5-1B-Q4_K_M.gguf` 与 `runtime/llama/llama-server.exe` 存在，或设置 `HAPPINESS_MODEL_PATH` / `HAPPINESS_LLAMA_DIR`；查看 `%APPDATA%\Happiness\llama_server.log`。
- **语音按钮不可用 / 识别不准**：确认已安装 `vosk`、`sounddevice` 并放好 Vosk 模型；检查麦克风是否被占用。Vosk 小模型更适合安静环境下的普通话短句，嘈杂环境、口音或专业名词可能识别不准，识别结果可以先手动修改再发送。
- **回复偶尔不通顺或跑题**：MiniCPM5 是约 10 亿参数的小模型，这属于模型能力边界；程序已做多候选择优与过滤，但无法保证每次都完美。
- **能用 GPU 吗？** 当前发布版固定纯 CPU 推理（`-ngl 0`），不依赖显卡驱动。
- **为什么 Release 附件很大？** 便携版内置约 656 MiB 的对话模型、约 65 MiB 的语音模型以及 Python/Qt/Vosk 运行时，换来解压即用、完全离线。

## 📄 许可与致谢

本项目以 [MIT License](LICENSE) 开源（Copyright © 2026 Jerry3814）。

第三方组件与模型遵循各自许可：

- 对话模型：[OpenBMB MiniCPM5-1B](https://github.com/OpenBMB/MiniCPM)（`Q4_K_M` GGUF 量化，模型权重许可以上游为准）
- 本地推理：[llama.cpp](https://github.com/ggml-org/llama.cpp)（MIT）
- 语音识别：[Vosk](https://alphacephei.com/vosk/) 0.3.45 + `vosk-model-small-cn-0.22`（Apache-2.0）
- 音频采集：[sounddevice](https://python-sounddevice.readthedocs.io/) 0.5.6 / PortAudio（MIT）
- 图形界面：[PyQt5](https://pypi.org/project/PyQt5/)（GPL v3 / 商业许可）

> 注意：PyQt5 采用 GPL v3（另有商业许可），对外分发二进制时请确认与项目许可的兼容性。
