"""Multi-key Gemini rotation pool — rotates keys on failure, raises if all fail."""

from __future__ import annotations

import threading
from typing import Callable, TypeVar

T = TypeVar("T")


class AIServiceUnavailableError(RuntimeError):
    """Raised when no Gemini API keys are available or all keys fail."""


class GeminiKeyPool:
    """Rotates across multiple Gemini API keys when one hits quota or fails."""

    def __init__(self, keys: list[str], model_name: str = "gemini-2.0-flash"):
        self.keys = [k.strip() for k in keys if k and k.strip()]
        self.model_name = model_name
        self._index = 0
        self._lock = threading.Lock()

    @property
    def has_keys(self) -> bool:
        return len(self.keys) > 0

    def run_with_rotation(self, fn: Callable[..., T]) -> T:
        """Execute `fn(genai_module, model_name)` trying each key until one succeeds."""
        if not self.keys:
            raise AIServiceUnavailableError(
                "AI service is unavailable: no Gemini API keys configured. "
                "Please add GEMINI_API_KEYS in .env and try again later."
            )

        import google.generativeai as genai

        with self._lock:
            start_idx = self._index

        last_err: Exception | None = None
        total = len(self.keys)

        for attempt in range(total):
            idx = (start_idx + attempt) % total
            key = self.keys[idx]
            try:
                genai.configure(api_key=key)
                result = fn(genai, self.model_name)
                with self._lock:
                    self._index = idx
                return result
            except Exception as exc:
                last_err = exc
                print(f"[AI] Gemini key #{idx + 1}/{total} failed ({str(exc)[:100]}); rotating...")

        raise AIServiceUnavailableError(
            "AI service is currently down or all Gemini API keys are exhausted. "
            f"Please check again later. (Last error: {str(last_err)[:120]})"
        )
