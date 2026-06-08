"""Local text formatting modes applied after the processing pipeline."""

from __future__ import annotations

import re
from enum import Enum


class FormatMode(str, Enum):
    NORMAL = "normal"
    SENTENCE = "sentence"
    LOWER = "lower"
    SNAKE = "snake"
    CAMEL = "camel"


def apply(text: str, mode: FormatMode | str) -> str:
    """Return *text* transformed according to *mode*.

    All modes strip leading/trailing whitespace first.
    Unknown mode strings fall back to NORMAL.
    """
    text = text.strip()
    if not text:
        return text

    try:
        mode = FormatMode(mode)
    except ValueError:
        return text

    if mode is FormatMode.NORMAL:
        return text

    if mode is FormatMode.SENTENCE:
        # Capitalize first character; ensure a trailing period.
        result = text[0].upper() + text[1:]
        if result and result[-1] not in ".!?":
            result += "."
        return result

    if mode is FormatMode.LOWER:
        result = text.lower()
        return result.rstrip(".!?,;:")

    if mode is FormatMode.SNAKE:
        result = text.lower()
        result = re.sub(r"[^\w\s]", "", result)    # strip punctuation
        result = re.sub(r"\s+", "_", result.strip())
        return result

    if mode is FormatMode.CAMEL:
        result = re.sub(r"[^\w\s]", "", text)      # strip punctuation
        words = result.split()
        if not words:
            return text
        return words[0].lower() + "".join(w.capitalize() for w in words[1:])

    return text  # unreachable, but satisfies type checkers
