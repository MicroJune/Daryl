# TypeLess-win7 PyInstaller spec (Vosk engine, compatible with Windows 7 SP1 x64)
#
# Build steps (using uv — run once to set up, then just step 4 for rebuilds):
#
#   1. uv python install 3.8
#   2. uv venv --python 3.8 .venv-win7
#   3. uv pip install --python .venv-win7\Scripts\python.exe -r requirements-win7.txt
#   4. .venv-win7\Scripts\python scripts/download_vosk_model.py   (one-time model download)
#   5. .venv-win7\Scripts\pyinstaller TypeLess-win7.spec
#
# Note: numpy<1.24 is required — numpy 1.24+ dropped Windows 7 support

import glob
import os

from PyInstaller.utils.hooks import collect_all

block_cipher = None

# Bundle UCRT DLLs for Windows 7 compatibility (api-ms-win-*.dll, ucrtbase.dll)
_ucrt_dir = os.path.join(os.path.dirname(SPEC), "assets", "ucrt_dlls")
_ucrt_binaries = [(dll, ".") for dll in glob.glob(os.path.join(_ucrt_dir, "*.dll"))]

_datas, _binaries, _hiddenimports = [], [], []
_binaries += _ucrt_binaries
for pkg in (
    "customtkinter",
    "vosk",        # Vosk DLLs (libvosk.dll, libfst*.dll, etc.)
    "sounddevice", # PortAudio DLL
    "numpy",       # numpy.libs/ OpenBLAS DLLs
):
    d, b, h = collect_all(pkg)
    _datas += d
    _binaries += b
    _hiddenimports += h

a = Analysis(
    ["app_win7.py"],
    pathex=["src"],
    binaries=_binaries,
    datas=_datas + [
        ("assets/models/vosk-cn", "assets/models/vosk-cn"),
        ("src/img", "src/img"),
    ],
    hiddenimports=_hiddenimports + [
        "keyboard",
        "mouse",
        "filelock",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "torch",
        "torchaudio",
        "funasr",
        "faster_whisper",
        "ctranslate2",
        "onnxruntime",
        "av",
        "scipy",
        "sklearn",
        "matplotlib",
        "IPython",
        "jupyter",
        "notebook",
        "huggingface_hub",
        "tokenizers",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

# Remove Windows 10/11 ucrtbase.dll — it depends on api-ms-win-core-sysinfo-l1-2-0.dll
# which doesn't exist on Windows 7. Let Windows 7 use its own (KB2999226) version.
a.binaries = [b for b in a.binaries if b[0].lower() != 'ucrtbase.dll']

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
    upx=False,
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
    name="TypeLess-win7",
)
