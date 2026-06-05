# TypeLess

Windows 桌面端语音转文字工具。按下快捷键开始录音，松开后自动将识别结果注入当前光标所在位置，支持记事本、浏览器、微信等各类应用。

提供两个版本：

| | TypeLess（完整版） | TypeLess-lite（轻量版） |
|---|---|---|
| 识别引擎 | FunASR · SenseVoiceSmall | faster-whisper · Whisper-base |
| 语言支持 | 中英文 + 多语言 + 情感标签 | 中英文 + 多语言 |
| 包体大小 | ~3 GB | ~400 MB |
| 内存占用 | ~3 GB | ~500 MB |
| 识别精度 | 高 | 中 |

## 功能

- 按键触发录音，再次按键停止，识别结果自动打字
- 支持键盘组合键和鼠标侧键作为触发热键
- 本地模型，无需联网，支持中英文及多语言
- 使用 `PostMessage(WM_CHAR)` 直接注入目标控件，不依赖焦点抢夺
- 始终置顶悬浮窗，点击不抢夺其他窗口焦点

## 系统要求

- Windows 10 / 11（64 位）
- Python 3.10 – 3.13（源码运行）
- 完整版推荐可用内存 ≥ 4 GB，轻量版 ≥ 1 GB

## 快速开始（源码运行）

```powershell
# 安装依赖并运行完整版
uv sync
uv run app.py

# 安装依赖并运行轻量版（首次需先下载模型）
uv sync --group lite
uv run --group lite python scripts/download_whisper.py
uv run --group lite python app_lite.py
```

首次点击 **Start Recording** 会加载语音模型（完整版约 10 秒，轻量版约 3 秒），加载完成后状态变为 **Ready**。

## 使用方式

1. 将光标放置在目标输入框（记事本、浏览器、微信等）
2. 按下快捷键（默认 `Ctrl+Shift+Space`）开始录音
3. 说话，再次按下快捷键停止
4. 识别结果自动注入光标位置

点击 **Change** 可自定义热键，支持键盘组合键或鼠标按键。

## 打包为 EXE

### 完整版

```powershell
uv sync --group dev
uv run --group dev pyinstaller TypeLess.spec
```

输出位于 `dist/TypeLess/`，运行 `TypeLess.exe`，无需安装 Python。产物约 3 GB。

### 轻量版

```powershell
# 1. 下载 Whisper-base 模型（仅需一次）
uv sync --group lite
uv run --group lite python scripts/download_whisper.py

# 2. 打包
uv sync --group dev
uv run --group dev --group lite pyinstaller TypeLess-lite.spec
```

输出位于 `dist/TypeLess-lite/`，运行 `TypeLess-lite.exe`。产物约 400 MB。

## 技术栈

| 模块 | 完整版 | 轻量版 |
|------|--------|--------|
| GUI | customtkinter | customtkinter |
| 语音识别 | FunASR · SenseVoiceSmall | faster-whisper · Whisper-base |
| 音频采集 | sounddevice | sounddevice |
| 热键 | keyboard · mouse | keyboard · mouse |
| 文字注入 | Windows `PostMessage(WM_CHAR)` | Windows `PostMessage(WM_CHAR)` |
| 打包 | PyInstaller | PyInstaller |

## 日志

运行日志位于 `%APPDATA%\TypeLess\logs\typeless.log`，可用于排查问题。
