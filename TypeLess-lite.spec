# TypeLess-lite PyInstaller spec (faster-whisper, no torch/funasr)
# Build: uv run --group dev --group lite pyinstaller TypeLess-lite.spec

from PyInstaller.utils.hooks import collect_all

block_cipher = None

_datas, _binaries, _hiddenimports = [], [], []
for pkg in (
    "customtkinter",
    "faster_whisper",
    "ctranslate2",    # native DLLs (ctranslate2.dll, libiomp5md.dll)
    "sounddevice",
    "huggingface_hub",
    "av",             # PyAV: 30 FFmpeg DLLs in av.libs/, imported by faster_whisper.audio
    "numpy",          # numpy.libs/ OpenBLAS DLLs
    "tokenizers",     # Rust-compiled .pyd binary
    "regex",          # C-compiled .pyd, required by tokenizers
    "sentencepiece",  # C++ .pyd, required by tokenizers
    "onnxruntime",    # required by faster_whisper.vad (top-level import in transcribe.py)
):
    d, b, h = collect_all(pkg)
    _datas += d
    _binaries += b
    _hiddenimports += h

a = Analysis(
    ["app_lite.py"],
    pathex=["src"],
    binaries=_binaries,
    datas=_datas + [
        ("assets/models/whisper-base", "assets/models/whisper-base"),
        ("src/img", "src/img"),
    ],
    hiddenimports=_hiddenimports + [
        "keyboard",
        "mouse",
        "filelock",
        "tqdm",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "torch",
        "torchaudio",
        "funasr",
        "modelscope",
        "scipy",
        "sklearn",
        "jieba",
        "llvmlite",
        "tiktoken",
        "matplotlib",
        "IPython",
        "jupyter",
        "notebook",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="TypeLess-lite",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="TypeLess-lite",
)
