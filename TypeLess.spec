# TypeLess PyInstaller spec
# Build: uv run pyinstaller TypeLess.spec

from PyInstaller.utils.hooks import collect_all, collect_data_files
from pathlib import Path

block_cipher = None

# Collect packages that embed data files or use dynamic imports
_datas, _binaries, _hiddenimports = [], [], []
for pkg in ("customtkinter", "funasr", "modelscope", "sounddevice", "torch", "torchaudio"):
    d, b, h = collect_all(pkg)
    _datas += d
    _binaries += b
    _hiddenimports += h

a = Analysis(
    ["app.py"],
    pathex=["src"],
    binaries=_binaries,
    datas=_datas + [
        ("assets/models/sensevoice-small", "assets/models/sensevoice-small"),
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
        "packaging.version",
        "packaging.specifiers",
        "packaging.requirements",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "matplotlib",
        "IPython",
        "jupyter",
        "notebook",
        "pytest",
        "unittest",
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
    upx=False,  # UPX can corrupt torch binaries
    console=True,  # TODO: set False after debugging
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    # icon="assets/icon.ico",  # uncomment after adding an .ico file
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
