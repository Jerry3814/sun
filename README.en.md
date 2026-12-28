# Happiness · Joyful Care (Achievement Edition)

English | [简体中文](README.md)

[![Release](https://img.shields.io/badge/release-v1.2.0-orange)](https://github.com/Jerry3814/sun/releases/latest)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%2B%20x64-1f6feb)](#download--run)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue)](#run-from-source)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

> A fully offline, local-first AI companion desktop app. Duoduo (多多) listens to you carefully, shares your happy moments, and stays with you through the hard ones.

Every reply — chat, opening greetings, emoji reactions, random words of care, and shop blessings — is generated on-device by **MiniCPM5-1B** (`Q4_K_M` GGUF, ~656 MiB) running through **llama.cpp** on the CPU. There are no canned reply scripts in the code. Voice input uses the **Vosk** Chinese small model and runs completely offline. The app makes no external network requests and never uploads your conversations or microphone audio.

![Chat interface](docs/screenshots/04_chat_full.png)

## ✨ Features

- 💬 **Local reply generation** — every reply is sampled multiple times; obvious repeats, customer-service tone, off-topic output and role mistakes are filtered out, and the most natural candidate is kept. The last few turns of conversation are used as context.
- 🎤 **Fully offline voice input** — click **🎤 语音输入**, speak Mandarin into the microphone and watch the transcript fill the input box in real time. Recording stops automatically after ~1.1 s of silence, or when you click the button again. The transcript is editable before sending.
- 😊 **Mood & intent awareness** — lightweight keyword rules detect greetings, sadness, tiredness, thanks, questions, self-introductions and more. They adjust the Joy index and add a per-turn hint to the model so replies acknowledge feelings first.
- 🏅 **18 achievement badges** — covering chat milestones, Joy levels, streaks, late-night / early-morning check-ins, coins, voice messages, emoji usage, acts of care, and shop collecting. The badge panel shows every badge with live progress, and unlock notifications pop up in-app.
- 🎁 **Emoji reactions & random care** — five mood emojis and a random-care button, each answered by a freshly generated message from the model.
- 🛒 **Joy Shop** — eight small gifts (10–100 coins). Redeeming one raises your Joy index, triggers a full-screen celebration, and asks the model to write a blessing on the spot.
- 💾 **Local persistence** — nickname, mood, Joy index, coins, badges and purchases are stored locally. Saves from v1.0/v1.1 are migrated automatically by filling in new fields.
- 🔒 **Privacy friendly** — the local model server binds only to a random port on `127.0.0.1` and is shut down together with the app. No telemetry, no cloud calls.

## 🖼️ Screenshots

| Welcome / first-run setup | Offline voice input |
| --- | --- |
| <img src="docs/screenshots/01_welcome.png" width="420"> | <img src="docs/screenshots/02_voice_input.png" width="420"> |
| Chat after voice input | Joy Shop |
| <img src="docs/screenshots/03_chat_after_voice.png" width="420"> | <img src="docs/screenshots/05_shop.png" width="420"> |
| Celebration overlay | Achievement badges |
| <img src="docs/screenshots/06_celebration.png" width="420"> | <img src="docs/screenshots/07_achievements.png" width="420"> |

More screenshots are in [docs/screenshots](docs/screenshots).

## 📥 Download & Run

Download **`Happiness-1.2.0-win64-portable.zip`** (~757 MiB) from [Releases](https://github.com/Jerry3814/sun/releases/latest), extract it, and run `Happiness.exe`. No installation or extra dependencies are required.

- Requirements: Windows 10 / 11 x64; CPU-only inference (no GPU needed); the model takes a few seconds to load on first launch.
- The archive already bundles the Python runtime, PyQt5, Vosk, sounddevice, the MiniCPM5-1B model, the Vosk Chinese speech model, and the llama.cpp runtime.
- Verify the download (PowerShell):

  ```powershell
  Get-FileHash .\Happiness-1.2.0-win64-portable.zip -Algorithm SHA256
  ```

  The expected value is listed in the corresponding Release notes.

On first launch, after the model loads, fill in your nickname, current mood and source, then click **开始喜悦之旅** ("Start the journey"). Subsequent launches load your saved state automatically. For full gameplay details (in Chinese), see [使用说明.txt](packaging/使用说明.txt).

## 🚀 Run from Source

You need Windows x64 and Python 3.9+ (3.9–3.11 recommended, matching the release build):

```powershell
git clone https://github.com/Jerry3814/sun.git
cd sun
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Three local resources are also required (they are not stored in Git):

1. `assets/MiniCPM5-1B-Q4_K_M.gguf` — the conversation model;
2. `assets/vosk-model-small-cn-0.22/` — the Vosk Chinese speech model;
3. `runtime/llama/llama-server.exe` plus its DLLs — the llama.cpp runtime.

The easiest way to get them: download and extract the portable release, then copy its `assets\` and `runtime\` folders into the repository root. See [assets/README.md](assets/README.md) for the exact layout. Paths can also be overridden with environment variables such as `HAPPINESS_MODEL_PATH`, `HAPPINESS_LLAMA_DIR` and `HAPPINESS_VOSK_MODEL`.

Then start the app:

```powershell
python happiness_gui.py
```

**Self-test mode** (verifies the model pipeline without showing the welcome dialog):

```powershell
python happiness_gui.py --self-test selftest.json
```

It runs a real "greeting → chat → shop blessing" sequence and writes the results to `selftest.json`.

**Legacy Flask web prototype** (historical, see [legacy/README.md](legacy/README.md)):

```powershell
pip install -r requirements-legacy.txt
python legacy\flask_web_app.py     # open http://127.0.0.1:5000 in a browser
```

## 🎮 Gameplay & Numbers

| Action | Joy index | Coins |
| --- | --- | --- |
| Send a message (after the model replies successfully) | Based on intent: sadness −3 to −8, tiredness/stress −1 to −4, otherwise 0 | +2 |
| Emoji reaction 😍 🥳 😊 🙂 😌 | Set directly to 95 / 85 / 78 / 65 / 50 | +1 |
| Random care 🎁 | — | +1 |
| Redeem a shop gift | +5 to +55 (capped at 100) | Costs 10 to 100 |
| Repeated interaction within 30 s | Streak +1 | — |

### The 18 badges

<details>
<summary>Expand to see all badges</summary>

- 🌱 **初次分享 / First Share** — send 1 message
- 💬 **话匣子 / Chatterbox** — send 10 messages
- 🗣️ **话匣子大师 / Master Chatterbox** — send 50 messages
- 🌟 **喜悦达人 / Joy Expert** — reach a Joy index of 90
- 🏆 **喜悦满格 / Full of Joy** — reach a Joy index of 100
- 🔥 **连续喜悦 / Joy Streak** — interact 3 times in a row
- ⚡ **热情如火 / Burning Passion** — interact 7 times in a row
- 🌙 **深夜陪伴 / Late-night Companion** — send a message between 22:00 and 05:00
- 🌅 **早安问候 / Morning Greeting** — send a message between 05:00 and 08:00
- 🪙 **金币小富翁 / Coin Tycoon** — hold 50 coins
- 🎤 **初次发声 / First Voice** — send 1 voice-input message
- 🎙️ **语音达人 / Voice Master** — send 10 voice-input messages
- 😊 **心情表达 / Mood Expresser** — complete 1 emoji reaction
- 🌈 **表情全才 / Emoji All-rounder** — use all 5 emojis
- 🎁 **暖心初遇 / First Care** — use random care once
- 💝 **暖心常客 / Care Regular** — use random care 5 times
- 🛍️ **初次兑换 / First Redemption** — redeem your first shop gift
- 🎒 **礼物收藏家 / Gift Collector** — own 5 different gifts

</details>

## 🧱 Project Structure

```text
.
├── happiness_gui.py          Main app: PyQt5 UI, state/gameplay logic, self-test entry
├── minicpm_engine.py         Local chat engine: llama-server lifecycle, prompts, sampling & filtering
├── voice_input.py            Offline voice input: sounddevice capture + Vosk recognition
├── happiness.ico             Application icon
├── assets/                   Where model weights go (not in git; see assets/README.md)
├── runtime/                  Where the llama.cpp runtime goes (not in git)
├── packaging/
│   ├── installer.iss         Inno Setup 6 installer script
│   └── 使用说明.txt           Detailed user manual (Chinese)
├── legacy/                   Legacy Flask web prototype + Daughter poetry model
├── docs/
│   ├── ARCHITECTURE.md       Developer-oriented architecture notes (Chinese)
│   └── screenshots/          UI screenshots
├── requirements.txt          Desktop app dependencies
├── requirements-legacy.txt   Legacy prototype dependencies
├── CHANGELOG.md
└── LICENSE                   MIT
```

### Architecture at a glance

```text
happiness_gui.py
   ├─▶ ModelWorker (QThread serial queue) ─▶ minicpm_engine.py
   │                                        │ HTTP /v1/chat/completions
   │                                        ▼
   │                               llama-server.exe (127.0.0.1:random port only)
   │                                        │ loads MiniCPM5-1B-Q4_K_M.gguf on CPU
   ├─▶ voice_input.py ─▶ sounddevice + Vosk (local, offline)
   └─▶ %APPDATA%\Happiness\state.json (atomic writes)
```

- The UI thread only renders and schedules; all model inference runs serially on the `ModelWorker` background thread, so the window stays responsive.
- Each reply is sampled multiple times (3 candidates by default, up to 5 if needed) and scored by heuristic rules: hard-reject phrase lists, repetition detection, customer-service tone penalties, and intent-aware bonuses/penalties.
- The inference server binds to a random free port on `127.0.0.1`; a Windows Job Object guarantees the child process exits with the app.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for a deeper implementation walkthrough (in Chinese).

## 💾 Data & Privacy

- Save file: `%APPDATA%\Happiness\state.json`
- Model server log: `%APPDATA%\Happiness\llama_server.log`
- Error log: `%APPDATA%\Happiness\error.log`
- Set `HAPPINESS_STATE_DIR` to use a different state directory.
- The uninstaller keeps your save data and logs by design; delete `%APPDATA%\Happiness` manually to remove all personal data.
- The app makes no external network requests at runtime; the model server listens on the loopback interface only. Both speech recognition and dialogue inference happen locally.

> ⚠️ This project is a small emotional-companionship / hobby tool and **is not a substitute for professional psychological counseling, medical diagnosis, or treatment**. If you are experiencing serious emotional distress, please reach out to a qualified professional or someone you trust.

## 🛠️ Build & Packaging

The release is built with **PyInstaller onedir**: `Happiness.exe` plus an `_internal/` dependency folder, with model weights and the llama.cpp runtime placed next to the exe in `assets/` and `runtime/llama/`. The repository includes an [Inno Setup script](packaging/installer.iss) that can produce an installer from a prepared build directory:

```text
ISCC.exe /DSourceDir="..\release\Happiness" /DOutputDir="..\release" packaging\installer.iss
```

> Note: the original PyInstaller build configuration was not preserved alongside the source. To recreate the portable package from source, build in onedir mode with the layout above and ship `assets/`, `runtime/llama/`, `happiness.ico` and `使用说明.txt` alongside the exe. Model weights, runtimes and archives are distributed through GitHub Releases only and are not committed to Git history.

## ❓ FAQ

- **"Model / runtime not found" on startup** — make sure `assets/MiniCPM5-1B-Q4_K_M.gguf` and `runtime/llama/llama-server.exe` exist, or set `HAPPINESS_MODEL_PATH` / `HAPPINESS_LLAMA_DIR`; check `%APPDATA%\Happiness\llama_server.log`.
- **Voice button unavailable / inaccurate recognition** — install `vosk` and `sounddevice` and place the Vosk model correctly; check whether the microphone is in use. The small Vosk model works best with Mandarin short sentences in quiet environments; noisy rooms, accents and technical terms may be misrecognized. You can always edit the transcript before sending.
- **Replies are occasionally awkward or off-topic** — MiniCPM5 is a ~1B-parameter model, so this is a model capability limit. The app samples multiple candidates and filters obvious failures, but cannot guarantee perfection.
- **GPU support?** The current release is CPU-only (`-ngl 0`) and needs no GPU driver.
- **Why is the Release asset so large?** The portable archive contains the ~656 MiB chat model, the ~65 MiB speech model, and the Python/Qt/Vosk runtime, so it works offline immediately after extraction.

## 📄 License & Credits

This project is open-sourced under the [MIT License](LICENSE) (Copyright © 2026 Jerry3814).

Third-party components and models remain under their own licenses:

- Dialogue model: [OpenBMB MiniCPM5-1B](https://github.com/OpenBMB/MiniCPM) (`Q4_K_M` GGUF quantization; model weights follow upstream terms)
- Local inference: [llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT)
- Speech recognition: [Vosk](https://alphacephei.com/vosk/) 0.3.45 + `vosk-model-small-cn-0.22` (Apache-2.0)
- Audio capture: [sounddevice](https://python-sounddevice.readthedocs.io/) 0.5.6 / PortAudio (MIT)
- GUI toolkit: [PyQt5](https://pypi.org/project/PyQt5/) (GPL v3 / commercial license)

> Note: PyQt5 is licensed under GPL v3 (or a commercial license). Please verify license compatibility before distributing binaries built with it.
