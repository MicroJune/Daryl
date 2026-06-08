"""Download the Vosk Chinese model into assets/models/vosk-cn/.

Run once before building TypeLess-win7:
    python scripts/download_vosk_model.py

Requires: Python 3.8+, internet access (model ~128 MB).
"""

from pathlib import Path
import sys
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

MODEL_NAME = "vosk-model-cn-0.22"
MODEL_URL = f"https://alphacephei.com/vosk/models/{MODEL_NAME}.zip"
MODELS_DIR = ROOT / "assets" / "models"
TARGET = MODELS_DIR / "vosk-cn"


def main() -> None:
    if TARGET.exists():
        print(f"Model already exists at: {TARGET}")
        return

    zip_path = MODELS_DIR / f"{MODEL_NAME}.zip"
    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Downloading {MODEL_URL}")
    print("Size: ~128 MB, please wait...")
    urllib.request.urlretrieve(MODEL_URL, zip_path, _show_progress)
    print()

    print("Extracting...")
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(MODELS_DIR)

    extracted = MODELS_DIR / MODEL_NAME
    extracted.rename(TARGET)
    zip_path.unlink()

    print(f"Done. Model ready at: {TARGET}")


def _show_progress(block_num: int, block_size: int, total_size: int) -> None:
    downloaded = block_num * block_size
    if total_size > 0:
        pct = min(100, downloaded * 100 // total_size)
        mb_done = downloaded // 1_048_576
        mb_total = total_size // 1_048_576
        print(f"\r  {pct}%  ({mb_done} / {mb_total} MB)", end="", flush=True)


if __name__ == "__main__":
    main()
