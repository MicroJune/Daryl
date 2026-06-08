# TypeLess

Windows 桌面端语音转文字工具。按下快捷键开始录音，松开后自动将识别结果注入当前光标所在位置，支持记事本、浏览器、微信等各类应用。

识别引擎：FunASR · SenseVoiceSmall，支持中英文及多语言，本地运行，无需联网。

## 功能

- 按键触发录音，再次按键停止，识别结果自动打字
- 支持键盘组合键和鼠标侧键作为触发热键
- 本地模型，无需联网，支持中英文及多语言
- 使用 `PostMessage(WM_CHAR)` 直接注入目标控件，不依赖焦点抢夺
- 始终置顶悬浮窗，点击不抢夺其他窗口焦点

## 系统要求

- Windows 10 / 11（64 位）
- Python 3.10 – 3.13（源码运行）
- 推荐可用内存 ≥ 4 GB

## 快速开始（源码运行）

```powershell
uv sync
uv run app.py
```

首次点击 **Start Recording** 会加载语音模型（约 10 秒），加载完成后状态变为 **Ready**。

## 使用方式

1. 将光标放置在目标输入框（记事本、浏览器、微信等）
2. 按下快捷键（默认 `Ctrl+Shift+Space`）开始录音
3. 说话，再次按下快捷键停止
4. 识别结果自动注入光标位置

点击 **Change** 可自定义热键，支持键盘组合键或鼠标按键。

## 打包为 EXE

```powershell
uv sync --group dev
uv run --group dev pyinstaller TypeLess.spec
```

输出位于 `dist/TypeLess/`，运行 `TypeLess.exe`，无需安装 Python。产物约 3 GB。

## 技术栈

| 模块 | 实现 |
|------|------|
| GUI | PyQt6 |
| 语音识别 | FunASR · SenseVoiceSmall |
| 音频采集 | sounddevice |
| 热键 | keyboard · mouse |
| 文字注入 | Windows `PostMessage(WM_CHAR)` |
| 打包 | PyInstaller |

## 日志

运行日志位于 `%APPDATA%\TypeLess\logs\typeless.log`，可用于排查问题。
