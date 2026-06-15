<div align="center">

# TypeLess

**Push-to-talk voice typing & real-time meeting translation for Windows — powered by local AI, no cloud, no subscription.**

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python)](https://python.org)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11-0078D4?logo=windows)](https://www.microsoft.com/windows)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)
[![Model](https://img.shields.io/badge/ASR-SenseVoiceSmall-orange)](https://github.com/FunAudioLLM/SenseVoice)
[![Model](https://img.shields.io/badge/ASR-Whisper-yellow)](https://github.com/openai/whisper)

*Type with your voice. In any app. Completely offline.*

[English](#features) · [中文说明](#功能特性)

</div>

---

## What is TypeLess?

TypeLess is a **Windows desktop push-to-talk dictation tool** that uses on-device AI to transcribe your speech and instantly type it wherever your cursor is — no cloud API, no internet required, no data leaves your machine.

Press a hotkey → speak → release → text appears at the cursor. That's it.

It also ships a **Meeting Mode**: capture your speaker output, detect speech with Silero VAD, transcribe with faster-whisper, and translate English ↔ Chinese in real time — all locally.

---

## Features

### 🎙️ Push-to-Talk Dictation
- Press any hotkey (keyboard combo or mouse side-button) to start recording
- Release to stop; transcribed text is injected instantly at the cursor
- Works in **any Win32 window**: Notepad, browsers, VS Code, Word, WeChat, Slack, terminals …
- Text injection via `PostMessage(WM_CHAR)` — no focus stealing, no window-switching glitches
- Multi-language: **Chinese, English, Japanese, Korean** and more (auto-detected)

### 🌐 Meeting Translation Mode
- Captures system audio (loopback — whatever plays through your speakers)
- **Silero VAD** detects sentence boundaries; no fixed-chunk splitting
- **faster-whisper** transcribes each utterance
- **NLLB-200** translates English → Chinese (or Chinese → English)
- Subtitle overlay appears on screen; disappears automatically

### ⚡ Performance & Privacy
- Fully **offline** — models run on your CPU (or CUDA GPU if available)
- SenseVoiceSmall model loads in ~10 s on CPU
- No telemetry, no account, no subscription

### 🖥️ UI / UX
- Always-on-top floating window (`WS_EX_NOACTIVATE` — clicking TypeLess never steals focus)
- Dark mode via PyQt6
- Customisable hotkey: any keyboard combo or mouse button (X1/X2 supported)

---

## 功能特性

- **按键即说，松键即输** — 按下快捷键开始录音，松开后识别结果自动注入光标所在位置
- **支持所有 Windows 应用** — 记事本、浏览器、微信、Word、VS Code、终端……
- **完全离线** — 语音模型本地运行，无需联网，数据不出本机
- **中英文及多语言** — SenseVoiceSmall 自动检测语种，支持中、英、日、韩等
- **会议实时翻译** — 捕获系统扬声器输出，自动分句、转录、翻译（英↔中）
- **悬浮窗不抢焦点** — 点击 TypeLess 窗口不会打断当前输入框的焦点
- **可自定义热键** — 任意键盘组合键或鼠标侧键

---

## Requirements

- **OS**: Windows 10 / 11 (64-bit)
- **Python**: 3.10 – 3.13 (for source runs)
- **RAM**: ≥ 4 GB available (8 GB recommended for Meeting Mode)
- **GPU** (optional): CUDA-capable GPU for faster inference

---

## Model Download

TypeLess uses four AI models. One must be downloaded manually; the rest are fetched automatically on first run.

### SenseVoiceSmall — required, manual download

The dictation engine. Download and place in `assets/models/sensevoice-small/`.

| Source | Link |
|---|---|
| ModelScope (国内推荐) | https://www.modelscope.cn/models/iic/SenseVoiceSmall |
| HuggingFace | https://huggingface.co/FunAudioLLM/SenseVoiceSmall |

Files needed inside `assets/models/sensevoice-small/`:

```
assets/models/sensevoice-small/
├── model.pt          # ~893 MB — main weights
├── model.py          # model definition
└── config.yaml       # inference config
```

> **Tip**: set `TYPELESS_MODEL_DIR` environment variable to use a custom path instead of the default location.

### Meeting Mode models — auto-downloaded on first use

These three models are downloaded automatically when you first start Meeting Mode (internet required once; cached locally afterwards).

| Model | Purpose | Source |
|---|---|---|
| `Systran/faster-whisper-base` | Speech recognition (~145 MB) | HuggingFace (auto) |
| `Silero VAD` | Voice activity detection (~2 MB) | HuggingFace (auto) |
| `facebook/nllb-200-distilled-600M` | Bidirectional translation (~600 MB; converted to CTranslate2 int8 on first run) | HuggingFace (auto) |

---

## Quick Start

### Run from source

```powershell
# Install uv if you haven't: https://docs.astral.sh/uv/
uv sync
uv run app.py
```

Click **Start Recording** on first launch — the AI model loads in the background (~10 s). Status changes to **Ready** when done.

### Download pre-built EXE

> Coming soon — check [Releases](../../releases).

---

## Usage

### Push-to-Talk Dictation

1. Place the cursor in any input field (browser address bar, chat box, document, …)
2. Press the hotkey (default: `Ctrl+Shift+Space`)
3. Speak
4. Press the hotkey again (or release, depending on mode) to stop
5. Transcribed text appears at the cursor automatically

Click **Change** in the UI to set a custom hotkey — keyboard combos (`Alt+\``, `Ctrl+F9`, …) or mouse side-buttons (X1/X2) are all supported.

### Meeting Translation Mode

1. Switch to **Meeting** tab
2. Select your audio output device (or leave as default)
3. Click **Start**
4. TypeLess listens to your speakers, detects speech, and shows bilingual subtitles
5. Click **Stop** when done

---

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    TypeLess (PyQt6 UI)                  │
│  ┌──────────────┐          ┌──────────────────────────┐ │
│  │  Dictation   │          │     Meeting Mode         │ │
│  │  Tab         │          │     Tab                  │ │
│  └──────┬───────┘          └───────────┬──────────────┘ │
└─────────┼──────────────────────────────┼────────────────┘
          │                              │
          ▼                              ▼
┌─────────────────┐          ┌───────────────────────────┐
│  HotkeyManager  │          │      MeetingPipeline      │
│                 │          │  ┌────────────────────┐   │
│  Win32          │          │  │  LoopbackCapture   │   │
│  RegisterHotKey │          │  │  (PyAudioWPatch)   │   │
│  (dedicated     │          │  └────────┬───────────┘   │
│   message loop  │          │           │               │
│   thread)       │          │  ┌────────▼───────────┐   │
└────────┬────────┘          │  │   VadSegmenter     │   │
         │                   │  │   (Silero VAD)     │   │
         ▼                   │  └────────┬───────────┘   │
┌────────────────┐           │           │               │
│ AudioRecorder  │           │  ┌────────▼───────────┐   │
│ (sounddevice   │           │  │    MeetingASR      │   │
│  16 kHz mono)  │           │  │ (faster-whisper)   │   │
└────────┬───────┘           │  └────────┬───────────┘   │
         │                   │           │               │
         ▼                   │  ┌────────▼───────────┐   │
┌────────────────┐           │  │  NllbTranslator    │   │
│ SenseVoice     │           │  │ (NLLB-200 / CT2)   │   │
│ Engine         │           │  └────────┬───────────┘   │
│ (FunASR)       │           └───────────┼───────────────┘
└────────┬───────┘                       │
         │                               │
         ▼                               ▼
┌─────────────────────────────────────────────────────────┐
│                   Text Injection                        │
│                                                         │
│  GetForegroundWindow → GetGUIThreadInfo → hwndFocus     │
│  PostMessage(WM_CHAR) per UTF-16 code unit              │
└─────────────────────────────────────────────────────────┘
```

### Key Design Decisions

| Decision | Approach | Why |
|---|---|---|
| Text injection | `PostMessage(WM_CHAR)` to `hwndFocus` | No focus stealing; works in standard Win32, browser, Office |
| Focus capture | `GetGUIThreadInfo` at recording start | Captures the real focused control HWND before hotkey fires |
| Non-activating window | `WS_EX_NOACTIVATE` on the TypeLess HWND | Clicking the overlay never disrupts user's active window |
| Hotkey implementation | Win32 `RegisterHotKey` in a dedicated message-loop thread | Survives focus changes and game input layers; no polling |
| VAD-first pipeline | Silero VAD segments audio before ASR | Eliminates mid-word splits from fixed-chunk processing |
| Offline models | `MODELSCOPE_OFFLINE=1`, bundled weights | No network dependency; deterministic; privacy |
| Process exit | `os._exit()` instead of `sys.exit()` | Daemon ASR/pipeline threads keep GIL active during cleanup — `os._exit()` terminates immediately |

---

## Technology Stack

| Component | Library / Model | Notes |
|---|---|---|
| GUI framework | **PyQt6** | Dark-mode, always-on-top, non-activating |
| Dictation ASR | **FunASR** + **SenseVoiceSmall** | Multilingual, local, ~10 s load on CPU |
| Meeting ASR | **faster-whisper** | CTranslate2-optimised Whisper; low-latency |
| Voice Activity Detection | **Silero VAD** | 512-sample chunks at 16 kHz; 600 ms silence gap |
| Translation | **NLLB-200 distilled 600M** on **CTranslate2** (int8) | Offline; bidirectional; greedy partials + beam-search finals |
| Audio capture (mic) | **sounddevice** | 16 kHz float32 mono |
| Audio capture (loopback) | **PyAudioWPatch** | WASAPI loopback — captures speaker output |
| Global hotkeys | **Win32 RegisterHotKey** + **keyboard** + **mouse** | Combo keys and mouse side-buttons |
| Text injection | **ctypes** → `User32.PostMessageW(WM_CHAR)` | Direct Win32 API, no SendInput focus issues |
| Packaging | **PyInstaller** | Single-folder EXE with bundled models |
| Dependency management | **uv** | Fast, reproducible |

---

## How It Works (Technical Deep Dive)

### 1. Text Injection Without Focus Stealing

Most dictation tools call `SetForegroundWindow` + `SendInput` to type text, which visibly steals focus. TypeLess uses a different approach:

```
recording start
    └─> GetForegroundWindow()          # capture target HWND
    └─> GetGUIThreadInfo(thread_id)    # get hwndFocus = actual focused control

transcription done
    └─> PostMessageW(hwndFocus, WM_CHAR, utf16_code_unit, 1)
        # Sent directly to the control; no focus change needed
```

Each UTF-16 code unit is posted as an individual `WM_CHAR` message. This works reliably for standard Win32 controls, Chromium-based browsers, and most Electron apps.

### 2. Global Hotkey via RegisterHotKey

The `HotkeyManager` spawns a **dedicated Win32 message-loop thread** that calls `RegisterHotKey`. This approach:
- Works even when the foreground application captures keyboard input (games, full-screen apps)
- Uses `MOD_NOREPEAT` to suppress auto-repeat floods
- Supports any modifier combination: `Ctrl`, `Alt`, `Shift`, `Win`
- Falls back to mouse-library hooks for mouse-button bindings (X1, X2, Middle)

### 3. Meeting Pipeline: VAD → ASR → Translate

```
Speaker output (WASAPI loopback, 16 kHz float32)
    │
    ▼
Silero VAD (512-sample chunks)
    │  detects speech start/end boundaries;
    │  also emits the in-progress buffer every ~1 s
    ▼
Utterance queue (bounded, max 5; oldest dropped on overflow)
    │                                 │
    ▼                                 ▼ (only while queue is idle)
faster-whisper FINAL pass         faster-whisper PARTIAL pass
(beam search, full quality)       (greedy, low latency)
    │                                 │
    ▼                                 ▼
NLLB-200 translation (CT2)        NLLB-200 greedy translation
(en→zh or zh→en, beam search)         │
    │                                 ▼
    ▼                             subtitle_partial → live text
subtitle_ready → final text       (replaced in place)
```

The VAD segmentation step is critical: it emits complete utterances rather than fixed-length chunks, eliminating the mid-word splits that plagued earlier fixed-chunk designs. While an utterance is still in progress, a greedy "partial" pass shows live subtitles within ~1–2 s of speech; the full-quality beam-search pass replaces them at the utterance boundary, so final accuracy is unchanged.

### 4. Non-Activating Overlay

The TypeLess window sets `WS_EX_NOACTIVATE` via `SetWindowLongW(GWL_EXSTYLE)` right after creation. This Windows extended style prevents the window from becoming the foreground application when clicked — the user can interact with TypeLess buttons without ever losing focus on their document or chat window.

---

## Build from Source / Package as EXE

```powershell
# Install dev dependencies (adds PyInstaller)
uv sync --group dev

# Build standalone EXE bundle
uv run --group dev pyinstaller TypeLess.spec
```

Output is in `dist/TypeLess/`. Run `TypeLess.exe` — no Python installation required.

> Bundle size is ~3 GB due to bundled PyTorch and AI model weights.

---

## Logs

```
%APPDATA%\TypeLess\logs\typeless.log
```

Structured log with timing info for each transcription step (audio duration, ASR latency, translation latency, total pipeline time).

---

## Known Limitations

- **Windows only** — text injection relies on Win32 APIs (`PostMessage`, `GetGUIThreadInfo`)
- **WeChat custom input box** — WeChat's non-standard input control may not respond to `WM_CHAR`; copy-paste fallback is the long-term solution
- **CPU inference** — model load time is ~10 s (SenseVoice) and ~5 s (Whisper); a CUDA GPU significantly reduces both load and inference time
- **Bundle size** — PyInstaller output is ~3 GB due to PyTorch and model weights

---

## Contributing

Issues and PRs are welcome. Please open an issue first for significant changes.

---

## License

MIT
