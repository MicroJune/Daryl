"""Extract UCRT DLLs from the official Python 3.8 embeddable zip.

The embed zip ships api-ms-win-*.dll + ucrtbase.dll for Windows 7 compatibility.
Run once before building TypeLess-win7:
    .venv-win7\Scripts\python scripts/download_ucrt_dlls.py
"""

from pathlib import Path
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "assets" / "ucrt_dlls"
EMBED_URL = "https://www.python.org/ftp/python/3.8.10/python-3.8.10-embed-amd64.zip"
EMBED_ZIP = ROOT / "assets" / "python-3.8-embed-amd64.zip"


def main() -> None:
    TARGET.mkdir(parents=True, exist_ok=True)

    existing = list(TARGET.glob("api-ms-win-*.dll"))
    if existing:
        print(f"UCRT DLLs already present ({len(existing)} files) in {TARGET}")
        return

    print(f"Downloading Python 3.8 embed zip (~7 MB) ...")
    urllib.request.urlretrieve(EMBED_URL, EMBED_ZIP, _progress)
    print()

    print("Extracting UCRT DLLs ...")
    count = 0
    with zipfile.ZipFile(EMBED_ZIP, "r") as zf:
        for name in zf.namelist():
            if name.startswith("api-ms-win-") or name == "ucrtbase.dll":
                zf.extract(name, TARGET)
                count += 1

    EMBED_ZIP.unlink()
    print(f"Extracted {count} DLLs to {TARGET}")


def _progress(block_num: int, block_size: int, total_size: int) -> None:
    downloaded = block_num * block_size
    if total_size > 0:
        pct = min(100, downloaded * 100 // total_size)
        print(f"\r  {pct}% ({downloaded // 1024} KB / {total_size // 1024} KB)", end="")


if __name__ == "__main__":
    main()
