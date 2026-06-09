"""Helsinki-NLP opus-mt-tc-big-en-zh — offline English → Chinese translation."""
from __future__ import annotations

import logging

LOGGER = logging.getLogger(__name__)
_MODEL_NAME = "Helsinki-NLP/opus-mt-en-zh"


class EnZhTranslator:
    """Translates English text to Simplified Chinese (local model, no API key needed)."""

    def __init__(self) -> None:
        self._tokenizer = None
        self._model = None

    def load(self) -> None:
        from transformers import MarianMTModel, MarianTokenizer
        LOGGER.info("Loading translation model %s", _MODEL_NAME)
        self._tokenizer = MarianTokenizer.from_pretrained(_MODEL_NAME)
        self._model = MarianMTModel.from_pretrained(_MODEL_NAME)
        self._model.eval()
        LOGGER.info("Translation model ready")

    def translate(self, text: str) -> str:
        if not text.strip():
            return ""
        inputs = self._tokenizer(
            [text],
            return_tensors="pt",
            padding=True,
            truncation=True,
            max_length=512,
        )
        import torch
        with torch.no_grad():
            outputs = self._model.generate(**inputs, num_beams=4, max_length=512)
        return self._tokenizer.decode(outputs[0], skip_special_tokens=True)

