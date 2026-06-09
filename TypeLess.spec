# TypeLess PyInstaller spec
# Build: uv run pyinstaller TypeLess.spec

from PyInstaller.utils.hooks import collect_all

block_cipher = None

# Packages that embed data files, C extensions, or use dynamic imports.
# PyQt6 is handled automatically by PyInstaller 6.x built-in hooks.
_datas, _binaries, _hiddenimports = [], [], []
for pkg in (
    "funasr",
    "modelscope",
    "sounddevice",
    "faster_whisper",
    "ctranslate2",    # faster-whisper C++ runtime
    "transformers",   # Helsinki-NLP translation
    "silero_vad",
    "pyaudiowpatch",
):
    d, b, h = collect_all(pkg)
    _datas += d
    _binaries += b
    _hiddenimports += h

a = Analysis(
    ["src/typeless/__main__.py"],
    pathex=["src"],
    binaries=_binaries,
    datas=_datas + [
        ("assets/models/sensevoice-small", "assets/models/sensevoice-small"),
        ("src/img", "src/img"),
    ],
    hiddenimports=_hiddenimports + [
        "torch",
        "torchaudio",
        "numpy",
        "soundfile",
        "keyboard",
        "mouse",
        "filelock",
        "huggingface_hub",
        "sentencepiece",
        "packaging.version",
        "packaging.specifiers",
        "packaging.requirements",
        "PyQt6.QtWidgets",
        "PyQt6.QtCore",
        "PyQt6.QtGui",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "matplotlib",
        "IPython",
        "jupyter",
        "notebook",
        "customtkinter",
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
    name="TypeLess",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # UPX can corrupt torch/ctranslate2 binaries
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="src/img/typeless.ico",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="TypeLess",
)
