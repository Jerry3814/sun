# 架构与实现说明

本文面向想修改或调试代码的开发者，说明喜悦关怀 · 成就版 v1.2.0 的运行方式与关键实现。用户向文档见根目录 [README.md](../README.md) 与 [packaging/使用说明.txt](../packaging/使用说明.txt)。

## 1. 运行时组成

| 组件 | 载体 | 作用 |
| --- | --- | --- |
| Python 进程 | `Happiness.exe`（PyInstaller 启动的 Python 3.9） | GUI、状态、调度 |
| `llama-server.exe` 子进程 | `runtime/llama/` | 加载 GGUF，在 CPU 上做文本生成 |
| MiniCPM5-1B GGUF | `assets/MiniCPM5-1B-Q4_K_M.gguf` | 对话/任务生成模型（约 688 MB） |
| Vosk 中文模型 | `assets/vosk-model-small-cn-0.22/` | 离线语音识别 |
| 存档与日志 | `%APPDATA%\Happiness\` | `state.json`、`llama_server.log`、`error.log` |

全程不需要外网。llama-server 仅监听 `127.0.0.1` 的随机空闲端口。

## 2. 线程与进程模型

```text
主线程（Qt 事件循环）
 ├─ JoyCareWindow            界面、状态机、徽章/商店/语音交互
 ├─ ModelWorker (QThread)    queue.Queue 串行消费 reply / poem 任务
 │    └─ MiniCPMEngine       urllib 调用本机 llama-server 的 HTTP 接口
 ├─ VoiceRecorder (QThread)  每次录音一个线程：sounddevice 回调入队 → Vosk 识别
 └─ llama-server.exe         独立子进程；父进程退出时由 Job Object 结束
```

- 推理是串行的：`chat_busy` 为真时发送、表情、关怀按钮禁用；语音录音期间发送也禁用。
- 模型结果通过 `generated` / `failed` 信号回到主线程，由 `_on_generated` / `_on_failed` 更新界面与状态。
- `--self-test` 模式不弹欢迎框，走「问候 → 聊天 → 商店兑换祝福」，用 60 秒超时与断言验证整条链路，结果写入 JSON。

## 3. 启动时序

1. `main()` 创建 `QApplication`、设置 Fusion 风格与全局样式。
2. `SpeechService(base_dir)`：导入 `sounddevice`/`vosk`，加载 Vosk 模型，挑选默认输入设备；任何失败只记录 `error`，不会让主程序崩溃。
3. `MiniCPMEngine(...)`：
   - `find_model_path()` / `find_llama_dir()` 支持 `HAPPINESS_MODEL_PATH`、`HAPPINESS_LLAMA_DIR` 覆盖，并在 `assets/`、`models/`、根目录等处查找；
   - `_free_port()` 取随机空闲端口；
   - 启动 `llama-server.exe -m <gguf> --host 127.0.0.1 --port <p> -c 4096 -t <4..8> -ngl 0 -np 1 --no-webui --reasoning off --alias minicpm5`，`CREATE_NO_WINDOW` 隐藏窗口；
   - 把子进程加入带 `KILL_ON_JOB_CLOSE` 的 Windows Job Object；轮询 `/health` 最长 120 秒；
   - 退出时 `shutdown()`：`terminate()` → 等待 5 秒 → `kill()`，或由 Job Object 兜底。
4. `JoyCareWindow` 构建界面并读取存档；`run_welcome()` 决定是弹欢迎框还是直接 `begin_session(...)`；随后用模型生成开场问候。
5. 关闭窗口时依次停止录音线程、排空/停止模型工作线程、关闭 llama-server。

## 4. 对话链路

1. `send_message()`：
   - 递增 `message_count`，按本地时间统计 `night_messages`（22–5 点）与 `early_messages`（5–8 点）；
   - 若是语音草稿则 `voice_count+1`，随后清空 `voice_draft`；
   - `touch_streak()`：距离上次互动不足 30 秒则 `streak+1`，否则重置为 1，并记录 `last_time`（毫秒时间戳）；
   - `judge(text)` → `(tone, joy_delta)`：关键词优先级为身份 > 问候 > 负面 > 疲惫/压力 > 感谢 > 提问 > 开心；`unhappy` 扣 3–8，`comfort` 扣 1–4，其余 0；
   - 把用户消息追加到 `history`（只保留最近 12 条）并提交 `reply` 任务。
2. `MiniCPMEngine.chat()` 构造消息：`CHAT_SYSTEM` + `_tone_hint()` 追加提示 + 5 组风格示范（`CHAT_SHOTS`）+ 最近 12 条历史 + 本轮输入。
3. `_best_of()` 最多生成 5 个候选（默认至少 3 个）：
   - `_clean()`：去角色名前缀、括号旁白、Markdown 标记、`<|im_end|>` 等；
   - `_assess()` 硬拒绝：为空/过短（可见字符 < 4）、命中 `_HARD_REJECT`、同字连 4 个、重复 bigram 占比 > 45% 或 > 28% 扣分等；
   - 软扣分：客服套话表、多个问号、长度、`extra_service_penalty`、与 few-shot 回答完全重复 (+0.45)、以括号开头 (+1.0)、以及 `adjust_fn` 的意图相关加减分；
   - 分数为 `-penalty`，取最大者；若全部被拒则回退到第一个非空候选。
4. 成功回调：应用 `joy_delta`、显示气泡、`reward_coins(2)`、`check_badges()`、把助手回复追加到 `history`、解除 `chat_busy`。
5. 失败回调：把 `error` 写入 `error.log`；若最后一条历史是用户消息则弹出；显示「模型暂时没有回应」，解除忙碌状态。

### 场景任务

- `greeting`：向新朋友问好，并在回复缺少昵称时补上 `昵称，`。
- `emoji`：根据被点亮的表情（狂喜/庆祝/愉快/满足/安宁）生成回应。
- `care`：从 `CARE_TOPICS` 中随机选一层关心之意，让模型改写成一两句。
- `blessing`：为刚兑换的礼物写祝福，结果异步显示在 `CelebrationOverlay` 上。

## 5. 语音输入状态机

- 常量：16000 Hz、单声道、int16、块 1600 样本（0.1 秒）；停顿 1.1 秒结束；无语音 8 秒超时；最长 30 秒。
- `VoiceRecorder.run()`：`sd.RawInputStream` 回调把 `bytes` 放入队列；循环取块交给 `KaldiRecognizer`：
  - `AcceptWaveform` 为真 → 取 `Result()` 整段加入 `segments`，清空部分结果并重置静音计数；
  - 否则取 `PartialResult()`：若变化则更新界面并重置静音计数；若已开始说话但部分结果为空则累加静音时间；
  - 说话中静音累计 ≥ 1.1 秒、未说话且总时长 ≥ 8 秒、或总时长 ≥ 30 秒时退出循环；
  - 结束后取 `FinalResult()`，与 `segments` 合并，空则发「没有听清」。
- 界面侧：`_voice_base_text` 保存开始录音时输入框已有文字，识别结果以空格拼接后回填；用户在识别期间仍可看到文本更新。只有 `recognized` 返回非空时才把 `voice_draft` 设为真，发送时计入 `voice_count`。

## 6. 状态与存档

`DEFAULT_STATE` 字段：

```json
{
  "nickname": "朋友", "mood": "开心", "source": "其他",
  "joy": 78, "coins": 0, "streak": 0, "last_time": 0,
  "message_count": 0, "badges": [], "purchases": {},
  "voice_count": 0, "emoji_count": 0, "emoji_used": [],
  "care_count": 0, "night_messages": 0, "early_messages": 0
}
```

- `load_state()` 逐字段合并默认值，整型字段容错转换，`joy` 夹在 20–100；非法 `badges`/`purchases`/`emoji_used` 类型回退为空。
- `save_state()` 先写 `state.json.tmp` 再 `os.replace` 原子替换；失败写 `error.log`。
- 存档目录：`HAPPINESS_STATE_DIR` 或 `%APPDATA%\Happiness`。
- 徽章是否解锁由 `badge_progress(state, id)` 的 `(当前, 目标)` 表决定；`check_badges()` 把新解锁的 id 写入 `badges`，保存并按 650 ms 间隔依次弹提示。成就面板对 `badges` 中已记录的、或当前进度已达标的都显示为已获得。

## 7. 数值定义

- 表情：😍 95、🥳 85、😊 78、🙂 65、😌 50（直接设置喜悦指数）。
- 商店（价格 / 喜悦）：阳光 10/5、热茶 15/8、小花 25/12、好歌 30/15、蛋糕 40/20、彩虹 60/30、幸运星 80/40、小烟花 100/55。
- 发送消息成功 +2 金币；表情互动 +1；随机关怀 +1。
- 连续互动窗口 30 秒。
- 18 枚徽章定义与进度表位于 `happiness_gui.py` 的 `BADGE_DEFS` 与 `badge_progress()`。

## 8. 已知边界与注意事项

- `judge()` 中问候/身份优先于负面情绪：「你好，我很难过」会被判为 `greeting`，不扣喜悦，提示词也走问候语气。
- 模型回复失败时，`message_count`、`streak`、`voice_count` 与夜间/清晨计数在发送前已经递增，不会回滚；失败只回滚 `history` 里的用户消息，且不发放金币与喜悦变化。
- `streak` 在 30 秒窗口内的任意互动（含表情、随机关怀）都会增加，可以较快达成 3/7 连。
- 质量过滤为启发式规则，1B 模型仍可能偶尔跑题、偏长或不通顺；`minicpm_engine.py` 顶部的提示词、采样参数与词表可按需调节。
- 语音识别适合安静环境下的普通话短句；嘈杂环境、口音与专业名词可能识别不准。
- 推理固定纯 CPU（`-ngl 0`），需要 Windows x64 上的 `llama-server.exe` 与配套 DLL。

## 9. 自检与调试

```powershell
# 端到端自检：问候 → 聊天 → 商店祝福
python happiness_gui.py --self-test selftest.json

# 用 WAV 验证语音识别（16 kHz 单声道 16bit）
$env:HAPPINESS_VOICE_TEST_WAV = "C:\path\to\test.wav"
$env:HAPPINESS_VOICE_TEST_OUTPUT = "voice_test.json"
python happiness_gui.py
```

也可以单独运行引擎做冒烟测试：

```powershell
python minicpm_engine.py
```

它会启动 llama-server、打印几轮示例对话并关闭服务。旧版 Daughter 引擎的演示见 [legacy/README.md](../legacy/README.md)。
