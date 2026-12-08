"""Configuration — credentials from .env, model knobs as a frozen dataclass.

The model is **fixed** to one id, and so is the prompt (``prompts.SYSTEM_PROMPT``).
``ModelParams`` holds only what the app actually sends; every field here was checked
against that model's ``supported_parameters`` on OpenRouter.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

from dotenv import load_dotenv

load_dotenv()  # reads .env from the project root

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

# --------------------------------------------------------------------- model
MODEL_ID = "x-ai/grok-4.6"

# USD per prompt token, under 200k. Above that the rate doubles. Used for the
# rough per-turn estimate in the sidebar.
PRICE_PROMPT = 0.000002


@dataclass(frozen=True)
class ModelParams:
    """What the app steers on this model, in one hashable object.

    Frozen so it can key Streamlit's ``cache_resource`` — change any field and the
    graph is rebuilt with the new settings.
    """

    temperature: float = 1.0
    top_p: float = 1.0
    include_usage: bool = True           # return token counts and cost

    def openrouter_extras(self) -> dict[str, Any]:
        """OpenRouter-specific body fields, passed through ``extra_body``."""
        return {"usage": {"include": True}} if self.include_usage else {}


@dataclass
class Settings:
    api_key: str = field(default_factory=lambda: os.getenv("OPENROUTER_API_KEY", "").strip())
    app_title: str = field(default_factory=lambda: os.getenv("APP_TITLE", "Novela"))

    # How many past messages `prepare` sends back with each turn.
    history_window: int = 20

    @property
    def key_is_set(self) -> bool:
        return bool(self.api_key) and not self.api_key.startswith("sk-or-v1-...")


settings = Settings()
