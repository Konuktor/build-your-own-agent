"""Environment-based configuration for provider-independent LLM access."""

from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_BASE_URL = "https://api.openai.com/v1"

ENV_API_KEY = "BYOA_API_KEY"
ENV_BASE_URL = "BYOA_BASE_URL"
ENV_MODEL = "BYOA_MODEL"


class ConfigurationError(Exception):
    """Raised when required environment configuration is missing."""


@dataclass(frozen=True)
class Settings:
    """Connection settings for an OpenAI-compatible chat completions API."""

    api_key: str
    base_url: str
    model: str


def load_settings(env: dict[str, str] | None = None, *, strict: bool = True) -> Settings:
    """Read BYOA_API_KEY / BYOA_BASE_URL / BYOA_MODEL.

    ``strict=False`` returns placeholder values instead of raising, which is
    useful for tools that can run entirely on the offline FakeLLM.
    """
    env = dict(os.environ if env is None else env)
    api_key = env.get(ENV_API_KEY, "")
    base_url = env.get(ENV_BASE_URL, DEFAULT_BASE_URL).rstrip("/")
    model = env.get(ENV_MODEL, "")

    missing = [name for name, value in ((ENV_API_KEY, api_key), (ENV_MODEL, model)) if not value]
    if strict and missing:
        raise ConfigurationError(
            "Missing required environment variables: "
            + ", ".join(missing)
            + ". Copy .env.example values into your shell, or run offline demos "
            "that use byoa.llm.FakeLLM (no key required)."
        )
    return Settings(api_key=api_key or "unset", base_url=base_url, model=model or "fake-model")
