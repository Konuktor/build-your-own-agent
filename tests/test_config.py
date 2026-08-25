from __future__ import annotations

import pytest

from byoa.config import ConfigurationError, load_settings


def test_load_settings_reads_env() -> None:
    settings = load_settings(
        {"BYOA_API_KEY": "k", "BYOA_BASE_URL": "http://x/v1/", "BYOA_MODEL": "m"}
    )
    assert settings.api_key == "k"
    # trailing slash is stripped so /chat/completions joins cleanly
    assert settings.base_url == "http://x/v1"
    assert settings.model == "m"


def test_load_settings_defaults_base_url() -> None:
    settings = load_settings({"BYOA_API_KEY": "k", "BYOA_MODEL": "m"})
    assert settings.base_url == "https://api.openai.com/v1"


def test_load_settings_strict_raises_with_guidance() -> None:
    with pytest.raises(ConfigurationError) as excinfo:
        load_settings({})
    assert "BYOA_API_KEY" in str(excinfo.value)
    assert "FakeLLM" in str(excinfo.value)


def test_load_settings_non_strict_fills_placeholders() -> None:
    settings = load_settings({}, strict=False)
    assert settings.api_key == "unset"
    assert settings.model == "fake-model"
