"""NLLB-200 on CTranslate2 — offline translation for meeting subtitles.

facebook/nllb-200-distilled-600M is downloaded once, converted to a CTranslate2
int8 model, and cached under the user cache dir; later loads use the converted
copy directly (no network needed).
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

LOGGER = logging.getLogger(__name__)

_HF_MODEL = "facebook/nllb-200-distilled-600M"

# Whisper language codes → NLLB language codes. Unknown sources fall back to
# English; the target is always en or zh for the subtitle display.
_NLLB_CODES = {
    "en": "eng_Latn",
    "zh": "zho_Hans",
    "ja": "jpn_Jpan",
    "ko": "kor_Hang",
    "de": "deu_Latn",
    "fr": "fra_Latn",
    "es": "spa_Latn",
    "ru": "rus_Cyrl",
    "pt": "por_Latn",
    "it": "ita_Latn",
}


def model_cache_dir() -> Path:
    override = os.environ.get("TYPELESS_NLLB_MODEL_DIR")
    if override:
        return Path(override).expanduser().resolve()
    from typeless.paths import user_cache_dir
    return user_cache_dir() / "models" / "nllb-200-distilled-600M-ct2-int8"


class NllbTranslator:
    """Translates text between languages with NLLB-200 (local, no API key)."""

    def __init__(self) -> None:
        self._translator = None
        self._tokenizer = None

    @property
    def needs_conversion(self) -> bool:
        """True when the one-time download + int8 conversion hasn't run yet."""
        return not (model_cache_dir() / "model.bin").exists()

    def load(self) -> None:
        import ctranslate2

        model_dir = model_cache_dir()
        if self.needs_conversion:
            LOGGER.info(
                "Converting %s to CTranslate2 int8 at %s (one-time)",
                _HF_MODEL, model_dir,
            )
            from ctranslate2.converters import TransformersConverter
            model_dir.parent.mkdir(parents=True, exist_ok=True)
            TransformersConverter(_HF_MODEL).convert(
                str(model_dir), quantization="int8", force=True
            )

        device = "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
        compute = "int8" if device == "cpu" else "int8_float16"
        LOGGER.info("Loading NLLB translator from %s on %s/%s", model_dir, device, compute)
        self._translator = ctranslate2.Translator(
            str(model_dir), device=device, compute_type=compute
        )
        from transformers import AutoTokenizer
        self._tokenizer = AutoTokenizer.from_pretrained(_HF_MODEL)
        LOGGER.info("NLLB translator ready")

    def translate(self, text: str, src: str, tgt: str, fast: bool = False) -> str:
        """Translate *text* between Whisper language codes (e.g. "en", "zh").

        ``fast=True`` uses greedy decoding for low-latency partial subtitles;
        the default beam search is kept for final, full-quality results.
        """
        if not text.strip():
            return ""
        src_code = _NLLB_CODES.get(src, _NLLB_CODES["en"])
        tgt_code = _NLLB_CODES.get(tgt, _NLLB_CODES["zh"])
        self._tokenizer.src_lang = src_code
        source = self._tokenizer.convert_ids_to_tokens(
            self._tokenizer.encode(text, truncation=True, max_length=512)
        )
        results = self._translator.translate_batch(
            [source],
            target_prefix=[[tgt_code]],
            beam_size=1 if fast else 4,
            max_decoding_length=512,
        )
        tokens = results[0].hypotheses[0]
        if tokens and tokens[0] == tgt_code:
            tokens = tokens[1:]
        return self._tokenizer.decode(
            self._tokenizer.convert_tokens_to_ids(tokens),
            skip_special_tokens=True,
        ).strip()
