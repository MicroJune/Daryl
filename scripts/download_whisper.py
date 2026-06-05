"""Download the Whisper-base model into assets/models/whisper-base/.

Run once before building TypeLess-lite:
    uv run --group lite python scripts/download_whisper.py
"""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

TARGET = ROOT / "assets" / "models" / "whisper-base"


def main() -> None:
    from faster_whisper import WhisperModel

    print(f"Downloading whisper-base model to {TARGET} ...")
    TARGET.mkdir(parents=True, exist_ok=True)
    # Loading with a HuggingFace repo name and download_root downloads all
    # required files directly into TARGET without a nested subdirectory.
    WhisperModel("base", download_root=str(TARGET), device="cpu", compute_type="int8")
    print(f"Model ready at: {TARGET}")


if __name__ == "__main__":
    main()
