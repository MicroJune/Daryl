"""Chinese-to-English translation via DashScope Qwen API.

Uses the OpenAI-compatible endpoint so no extra SDK dependency is required —
only the stdlib urllib is used for the HTTP call.
"""

from __future__ import annotations

import json
import logging
import threading
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

LOGGER = logging.getLogger(__name__)

_DASHSCOPE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
_DEFAULT_MODEL = "qwen-plus"
_TIMEOUT_SECONDS = 20

_SYSTEM_PROMPT = (
    "You are a professional translator. "
    "Translate the following Chinese text into natural, fluent English. "
    "Return only the translated text — no explanations, no alternatives, no extra content."
)


class TranslationError(Exception):
    """Raised when a translation request fails."""


class Translator:
    """Translates text using DashScope's Qwen model via the OpenAI-compatible API.

    A single instance can be reused across multiple calls; it is thread-safe.
    """

    def __init__(self, api_key: str, model: str = _DEFAULT_MODEL) -> None:
        if not api_key:
            raise ValueError("api_key must not be empty")
        self._api_key = api_key
        self._model = model

    def translate_async(
        self,
        text: str,
        on_result: Callable[[str], Any],
        on_error: Callable[[str], Any],
    ) -> None:
        """Start an async translation in a daemon thread.

        Callbacks are invoked from the worker thread — callers that update a
        GUI must dispatch back to the main thread themselves (e.g. `after(0, ...)`).
        """
        threading.Thread(
            target=self._run,
            args=(text, on_result, on_error),
            daemon=True,
            name="translate",
        ).start()

    # Uniform interface shared with Polisher so both can be used in a pipeline.
    process_async = translate_async

    # ------------------------------------------------------------------ #
    # Private helpers
    # ------------------------------------------------------------------ #

    def _run(
        self,
        text: str,
        on_result: Callable[[str], Any],
        on_error: Callable[[str], Any],
    ) -> None:
        try:
            on_result(self._call_api(text))
        except TranslationError as exc:
            LOGGER.error("Translation failed: %s", exc)
            on_error(str(exc))
        except Exception as exc:
            LOGGER.exception("Unexpected translation error")
            on_error(f"Unexpected error: {exc}")

    def _call_api(self, text: str) -> str:
        """Perform a synchronous HTTP POST and return the translated string."""
        payload = json.dumps(
            {
                "model": self._model,
                "messages": [
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {"role": "user", "content": text},
                ],
            },
            ensure_ascii=False,
        ).encode("utf-8")

        req = urllib.request.Request(
            _DASHSCOPE_URL,
            data=payload,
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json; charset=utf-8",
            },
        )

        try:
            with urllib.request.urlopen(req, timeout=_TIMEOUT_SECONDS) as resp:
                body = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:200]
            raise TranslationError(f"HTTP {exc.code}: {detail}") from exc
        except OSError as exc:
            raise TranslationError(f"Network error: {exc}") from exc

        try:
            data = json.loads(body)
            return data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, json.JSONDecodeError) as exc:
            raise TranslationError(f"Unexpected API response: {body[:200]}") from exc
