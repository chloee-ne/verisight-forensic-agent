"""Multi-provider OpenAI-compatible API client (Meta, Gemini, OpenAI, Ollama, custom).

    from agent_kit.client import make_client
    client = make_client()
    response = client.responses.create(model="muse-spark-1.3", input="Hello")
    print(response.output_text)

Configure via MODEL_PROVIDER (default: meta), MODEL_API_KEY, and optional
MODEL_API_BASE_URL / MODEL_API_MODEL overrides in agent/.env.
The API key stays inside the client; traces never see it. The SDK retries rate
limits (429) and overloads (503) on its own, waiting as long as the API asks.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from openai import OpenAI

DEFAULT_BASE_URL = "https://api.meta.ai/v1"
MAX_RETRIES = 4
TIMEOUT_SECONDS = 180


@dataclass(frozen=True)
class ProviderPreset:
    name: str
    base_url: str
    default_model: str
    key_env_vars: tuple[str, ...]
    requires_api_key: bool = True


PROVIDER_PRESETS: dict[str, ProviderPreset] = {
    "meta": ProviderPreset(
        name="meta",
        base_url="https://api.meta.ai/v1",
        default_model="muse-spark-1.3",
        key_env_vars=("MODEL_API_KEY",),
        requires_api_key=True,
    ),
    "gemini": ProviderPreset(
        name="gemini",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        default_model="gemini-2.5-flash",
        key_env_vars=("MODEL_API_KEY", "GEMINI_API_KEY"),
        requires_api_key=True,
    ),
    "openai": ProviderPreset(
        name="openai",
        base_url="https://api.openai.com/v1",
        default_model="gpt-4.1",
        key_env_vars=("MODEL_API_KEY", "OPENAI_API_KEY"),
        requires_api_key=True,
    ),
    "ollama": ProviderPreset(
        name="ollama",
        base_url="http://127.0.0.1:11434/v1",
        default_model="llama3.2-vision",
        key_env_vars=("MODEL_API_KEY",),
        requires_api_key=False,
    ),
}


class MissingKeyError(RuntimeError):
    pass


def resolve_provider(provider_name: str | None = None) -> ProviderPreset:
    """Resolve a provider preset from MODEL_PROVIDER (defaults to 'meta')."""
    raw = (
        provider_name
        if provider_name is not None
        else os.environ.get("MODEL_PROVIDER", "meta")
    )
    normalized = raw.strip().lower() or "meta"
    if normalized in PROVIDER_PRESETS:
        return PROVIDER_PRESETS[normalized]
    if normalized == "custom":
        base_url = os.environ.get("MODEL_API_BASE_URL", "").strip()
        if not base_url:
            raise ValueError(
                "MODEL_PROVIDER=custom requires MODEL_API_BASE_URL to be set in agent/.env"
            )
        return ProviderPreset(
            name="custom",
            base_url=base_url,
            default_model=os.environ.get("MODEL_API_MODEL", "").strip() or "muse-spark-1.3",
            key_env_vars=("MODEL_API_KEY",),
            requires_api_key=True,
        )
    supported = ", ".join((*PROVIDER_PRESETS.keys(), "custom"))
    raise ValueError(
        f"Unsupported MODEL_PROVIDER {normalized!r}. Choose one of: {supported}."
    )


def _resolve_api_key(preset: ProviderPreset) -> str:
    for env_name in preset.key_env_vars:
        value = os.environ.get(env_name, "").strip()
        if value:
            return value
    if not preset.requires_api_key:
        return "ollama"
    joined = " or ".join(preset.key_env_vars)
    raise MissingKeyError(
        f"{joined} is not set for MODEL_PROVIDER={preset.name}: add it to agent/.env"
    )


def make_client(provider_name: str | None = None) -> OpenAI:
    """Return an OpenAI-compatible client configured for the selected MODEL_PROVIDER."""
    preset = resolve_provider(provider_name)
    key = _resolve_api_key(preset)
    base_url = os.environ.get("MODEL_API_BASE_URL", "").strip() or preset.base_url
    return OpenAI(
        api_key=key,
        base_url=base_url,
        max_retries=MAX_RETRIES,
        timeout=TIMEOUT_SECONDS,
    )
