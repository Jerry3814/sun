# assets / runtime 目录说明

大体积的模型权重与二进制运行时不纳入 Git，本目录在仓库中只保留这份说明。
运行源码版之前，请按下面的结构放置文件（可从 [Releases](https://github.com/Jerry3814/sun/releases/latest) 的便携版压缩包中解压得到）。

## 必需的本地资源

```text
Happiness/                          （源码根目录）
├── assets/
│   ├── MiniCPM5-1B-Q4_K_M.gguf     对话模型（约 656 MiB，必须）
│   └── vosk-model-small-cn-0.22/   中文语音识别模型（约 65 MiB，语音输入必须）
└── runtime/
    └── llama/
        ├── llama-server.exe        llama.cpp Windows x64 CPU 运行时
        └── *.dll                   运行所需的 DLL
```

- 对话模型：OpenBMB MiniCPM5-1B 的 `Q4_K_M` GGUF 量化版本。
- 语音模型：Vosk `vosk-model-small-cn-0.22`，目录中应包含 `conf/model.conf` 等文件。
- 推理运行时：llama.cpp 官方 Windows x64 CPU 预编译版本（说明文档记录为 b13743），
  `runtime/llama/llama-server.exe` 必须与同目录 DLL 一起存在。

## 路径覆盖（环境变量）

| 环境变量 | 作用 |
| --- | --- |
| `HAPPINESS_MODEL_PATH` | 指定 MiniCPM5 GGUF 模型文件路径 |
| `HAPPINESS_LLAMA_DIR` | 指定包含 `llama-server.exe` 的目录 |
| `HAPPINESS_VOSK_MODEL` | 指定 Vosk 语音模型目录 |
| `HAPPINESS_STATE_DIR` | 指定存档目录（默认 `%APPDATA%\Happiness`） |
| `HAPPINESS_ASSET_DIR` | 旧版 Flask / 图标查找使用的资源目录（需含 `model.safetensors`） |

> 模型权重有各自的上游许可与使用条款，请遵循 OpenBMB、Vosk 及 llama.cpp 的原始许可。
