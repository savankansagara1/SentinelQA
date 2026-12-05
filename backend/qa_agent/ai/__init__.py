"""AI package — Gemini key rotation and multimodal vision analysis."""

from .key_pool import AIServiceUnavailableError, GeminiKeyPool
from .vision import analyze_screenshot

__all__ = ["AIServiceUnavailableError", "GeminiKeyPool", "analyze_screenshot"]
