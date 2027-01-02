"""Multi-provider OpenAI-compatible API client (Meta, Nebius, Gemini, OpenAI, Ollama, custom).

    from agent_kit.client import make_client
    client = make_client()
    response = client.responses.create(model="nvidia/Nemotron-3.5-Super-VL", input="Hello")
    print(response.output_text)

Configure via MODEL_PROVIDER (default: meta; set to nebius for Nebius Token Factory),
MODEL_API_KEY / NEBIUS_API_KEY, and optional MODEL_API_BASE_URL / MODEL_API_MODEL
overrides in agent/.env.

For Nebius Token Factory (https://api.tokenfactory.nebius.com/v1/), make_client() wraps
the OpenAI SDK client in a ChatCompletionsClient adapter with:
  - Hybrid Nemotron routing (nvidia/Nemotron-3.5-Super-VL + nvidia/Nemotron-3_5-Lightning)
  - Role-based dynamic reasoning toggle (chat_template_kwargs.enable_thinking)
  - Reasoning-delta separation and finish_reason=="length" truncation guard + retry
  - Live catalog & pricing lookup via GET /v1/models?verbose=true
  - Distinct HTTP 429 (dynamic rate limit) vs HTTP 529 (overloaded) backoff with jitter
  - Automatic Prefix Caching telemetry (cached_input_tokens)
"""

from __future__ import annotations

import json
import os
import random
import re
import time
from dataclasses import dataclass, field
from typing import Any

import httpx
from openai import OpenAI

DEFAULT_BASE_URL = "https://api.meta.ai/v1"
NEBIUS_BASE_URL = "https://api.tokenfactory.nebius.com/v1/"
NEBIUS_DEFAULT_MODEL = "nvidia/Nemotron-3.5-Super-VL"
NEBIUS_LIGHTNING_MODEL = "nvidia/Nemotron-3_5-Lightning"
MAX_RETRIES = 4
TIMEOUT_SECONDS = 180
DEFAULT_MAX_TOKENS = 16384
EXPANDED_MAX_TOKENS = 32768

_JSON_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL | re.IGNORECASE)

# Public serverless model regions on Nebius Token Factory (verified Oct/Dec 2026)
NEBIUS_MODEL_REGIONS: dict[str, str] = {
    "nvidia/Nemotron-3.5-Super-VL": "us-north1",
    "nvidia/Nemotron-3_5-Lightning": "eu-north1",
}

# Fallback public Token Factory rates (USD per 1M tokens) when /v1/models?verbose=true is not fetched
NEBIUS_DEFAULT_PRICING_PER_1M: dict[str, dict[str, float]] = {
    "nvidia/Nemotron-3.5-Super-VL": {
        "input": 0.30,
        "cached_input": 0.06,
        "output": 0.90,
    },
    "nvidia/Nemotron-3_5-Lightning": {
        "input": 0.06,
        "cached_input": 0.06,
        "output": 0.24,
    },
}

# Roles that require deep chain-of-thought reasoning vs fast deterministic transcription/triage
_THINKING_ON_ROLES = frozenset({
    "contradiction_audit",
    "signature_screening",
    "damages_audit",
    "adversarial_audit",
    "verification",
    "memo_synthesis",
})
_THINKING_OFF_ROLES = frozenset({
    "transcription",
    "ocr_cleanup",
    "text_triage",
    "privilege_screen",
    "classification",
})
_LIGHTNING_ELIGIBLE_ROLES = frozenset({
    "text_triage",
    "privilege_screen",
    "classification",
    "text_cross_check",
})


@dataclass(frozen=True)
class ProviderPreset:
    name: str
    base_url: str
    default_model: str
    key_env_vars: tuple[str, ...]
    requires_api_key: bool = True
    api_mode: str = "responses"  # "responses" or "chat_completions"


PROVIDER_PRESETS: dict[str, ProviderPreset] = {
    "meta": ProviderPreset(
        name="meta",
        base_url="https://api.meta.ai/v1",
        default_model="muse-spark-1.3",
        key_env_vars=("MODEL_API_KEY",),
        requires_api_key=True,
        api_mode="responses",
    ),
    "nebius": ProviderPreset(
        name="nebius",
        base_url=NEBIUS_BASE_URL,
        default_model=NEBIUS_DEFAULT_MODEL,
        key_env_vars=("NEBIUS_API_KEY", "MODEL_API_KEY"),
        requires_api_key=True,
        api_mode="chat_completions",
    ),
    "gemini": ProviderPreset(
        name="gemini",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        default_model="gemini-2.5-flash",
        key_env_vars=("MODEL_API_KEY", "GEMINI_API_KEY"),
        requires_api_key=True,
        api_mode="responses",
    ),
    "openai": ProviderPreset(
        name="openai",
        base_url="https://api.openai.com/v1",
        default_model="gpt-4.1",
        key_env_vars=("MODEL_API_KEY", "OPENAI_API_KEY"),
        requires_api_key=True,
        api_mode="responses",
    ),
    "ollama": ProviderPreset(
        name="ollama",
        base_url="http://127.0.0.1:11434/v1",
        default_model="llama3.2-vision",
        key_env_vars=("MODEL_API_KEY",),
        requires_api_key=False,
        api_mode="responses",
    ),
}


class MissingKeyError(RuntimeError):
    pass


class TruncatedResponseError(RuntimeError):
    """Raised when the model hits finish_reason=='length' even after budget expansion."""


# ---- Nebius Token Factory hybrid routing, thinking toggle & catalog ----------


def nebius_lightning_model() -> str:
    return os.environ.get("NEBIUS_LIGHTNING_MODEL", "").strip() or NEBIUS_LIGHTNING_MODEL


def select_nebius_model(
    task_role: str | None = None,
    *,
    has_images: bool = False,
    default_model: str = NEBIUS_DEFAULT_MODEL,
) -> str:
    """Route pure-text triage/classification to Nemotron-3.5-Lightning; keep VL on Super VL."""
    if has_images:
        return default_model
    role = (task_role or "").strip().lower()
    if role in _LIGHTNING_ELIGIBLE_ROLES:
        return nebius_lightning_model()
    return default_model


def resolve_thinking_config(task_role: str | None = None) -> dict[str, Any]:
    """Return role-appropriate chat_template_kwargs + sampling for Nemotron 3.5 Super VL."""
    role = (task_role or "").strip().lower()
    if role in _THINKING_OFF_ROLES:
        return {
            "temperature": 0.6,
            "top_p": 0.95,
            "extra_body": {"chat_template_kwargs": {"enable_thinking": False}},
        }
    if role in _THINKING_ON_ROLES:
        return {
            "extra_body": {"chat_template_kwargs": {"enable_thinking": True}},
        }
    return {}


def estimate_nebius_cost_usd(
    model: str,
    *,
    input_tokens: int,
    output_tokens: int,
    cached_input_tokens: int = 0,
    pricing_override: dict[str, float] | None = None,
) -> float:
    """Estimate USD cost separating uncached input, cached prefix input, and output tokens."""
    rates = pricing_override or NEBIUS_DEFAULT_PRICING_PER_1M.get(
        model, NEBIUS_DEFAULT_PRICING_PER_1M[NEBIUS_DEFAULT_MODEL]
    )
    cached = max(0, min(int(cached_input_tokens), int(input_tokens)))
    uncached = max(0, int(input_tokens) - cached)
    cost = (
        (uncached / 1_000_000.0) * float(rates.get("input", 0.30))
        + (cached / 1_000_000.0) * float(rates.get("cached_input", rates.get("input", 0.06)))
        + (max(0, int(output_tokens)) / 1_000_000.0) * float(rates.get("output", 0.90))
    )
    return round(cost, 6)


def fetch_nebius_catalog(
    base_url: str = NEBIUS_BASE_URL,
    api_key: str | None = None,
    *,
    timeout: float = 15.0,
) -> dict[str, dict[str, Any]]:
    """Query GET /v1/models?verbose=true to verify live case-sensitive model IDs and pricing."""
    key = (api_key or os.environ.get("NEBIUS_API_KEY") or os.environ.get("MODEL_API_KEY") or "").strip()
    url = base_url.rstrip("/") + "/models"
    headers = {"Accept": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    response = httpx.get(url, params={"verbose": "true"}, headers=headers, timeout=timeout)
    response.raise_for_status()
    payload = response.json()
    catalog: dict[str, dict[str, Any]] = {}
    for entry in payload.get("data") or []:
        if not isinstance(entry, dict) or not entry.get("id"):
            continue
        model_id = str(entry["id"])
        pricing = entry.get("pricing") if isinstance(entry.get("pricing"), dict) else {}
        catalog[model_id] = {
            "id": model_id,
            "context_length": entry.get("context_length") or entry.get("max_model_len"),
            "pricing": pricing,
            "owned_by": entry.get("owned_by", ""),
            "region": NEBIUS_MODEL_REGIONS.get(model_id, entry.get("region", "unknown")),
        }
    return catalog


def _parse_rate_limit_headers(headers: Any) -> dict[str, Any]:
    if not headers:
        return {}
    lowered = {str(k).lower(): str(v) for k, v in dict(headers).items()}
    parsed: dict[str, Any] = {}
    for key in (
        "x-ratelimit-remaining-requests",
        "x-ratelimit-remaining-tokens",
        "x-ratelimit-over-limit",
        "retry-after",
    ):
        if key in lowered:
            parsed[key] = lowered[key]
    return parsed


def _retry_delay_seconds(status_code: int, attempt: int, headers: dict[str, Any]) -> float:
    """Compute distinct backoff for HTTP 429 (dynamic rate limit) vs HTTP 529 (overloaded)."""
    retry_after = headers.get("retry-after")
    if retry_after:
        try:
            base = max(0.25, float(retry_after))
            return base + random.uniform(0.05, 0.35)
        except ValueError:
            pass
    if status_code == 529:
        # Overloaded backend: back off slightly more aggressively with jitter
        return min(30.0, (1.5 * (2 ** attempt)) + random.uniform(0.2, 0.9))
    # 429 dynamic rate limit (15-min burst window)
    return min(20.0, (1.0 * (2 ** attempt)) + random.uniform(0.1, 0.5))


# ---- Responses-API-to-Chat-Completions adapter (for Nebius Token Factory) ----


@dataclass
class _AdaptedUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    cached_input_tokens: int = 0
    reasoning_tokens: int = 0

    def model_dump(self, mode: str = "json", exclude_none: bool = True) -> dict[str, int]:
        data = {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
        }
        if self.cached_input_tokens:
            data["cached_input_tokens"] = self.cached_input_tokens
        if self.reasoning_tokens:
            data["reasoning_tokens"] = self.reasoning_tokens
        return data


@dataclass
class _AdaptedFunctionCall:
    call_id: str
    name: str
    arguments: str
    type: str = "function_call"

    def model_dump(self, mode: str = "json", exclude_none: bool = True) -> dict[str, Any]:
        return {
            "type": self.type,
            "call_id": self.call_id,
            "name": self.name,
            "arguments": self.arguments,
        }


@dataclass
class _AdaptedMessage:
    text: str
    role: str = "assistant"
    type: str = "message"

    @property
    def content(self) -> list[dict[str, str]]:
        return [{"type": "output_text", "text": self.text}]

    def model_dump(self, mode: str = "json", exclude_none: bool = True) -> dict[str, Any]:
        return {
            "type": self.type,
            "role": self.role,
            "content": self.content,
        }


@dataclass
class _AdaptedResponse:
    output: list[Any]
    output_text: str
    usage: _AdaptedUsage
    model: str = ""
    raw_response: Any = None
    reasoning_text: str = ""
    finish_reason: str = ""
    rate_limit_headers: dict[str, Any] = field(default_factory=dict)


def _to_plain_item(item: Any) -> dict[str, Any]:
    if isinstance(item, dict):
        return item
    if hasattr(item, "model_dump"):
        return item.model_dump(mode="json", exclude_none=True)
    return {
        k: getattr(item, k)
        for k in ("type", "role", "content", "call_id", "name", "arguments", "output")
        if hasattr(item, k)
    }


def _convert_content_parts(content: Any) -> Any:
    """Convert Responses API content blocks into Chat Completions content parts."""
    if isinstance(content, str) or content is None:
        return content
    if not isinstance(content, list):
        return str(content)

    parts: list[dict[str, Any]] = []
    for part in content:
        if isinstance(part, str):
            parts.append({"type": "text", "text": part})
            continue
        if not isinstance(part, dict):
            part = _to_plain_item(part)
        ptype = part.get("type")
        if ptype in ("input_text", "output_text", "text"):
            parts.append({"type": "text", "text": str(part.get("text", ""))})
        elif ptype == "input_image":
            image_url = part.get("image_url")
            if isinstance(image_url, dict):
                parts.append({"type": "image_url", "image_url": image_url})
            elif isinstance(image_url, str):
                parts.append({"type": "image_url", "image_url": {"url": image_url}})
        elif ptype == "image_url":
            parts.append(part)
        else:
            parts.append({"type": "text", "text": json.dumps(part)})

    if len(parts) == 1 and parts[0].get("type") == "text":
        return parts[0]["text"]
    return parts


def _messages_contain_images(messages: list[dict[str, Any]]) -> bool:
    for msg in messages:
        content = msg.get("content")
        if isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and part.get("type") == "image_url":
                    return True
    return False


def _convert_input_to_chat_messages(
    input_payload: Any, instructions: str | None = None
) -> list[dict[str, Any]]:
    """Translate Responses API instructions + input list into Chat Completions messages."""
    messages: list[dict[str, Any]] = []
    if instructions:
        messages.append({"role": "system", "content": instructions})

    if isinstance(input_payload, str):
        messages.append({"role": "user", "content": input_payload})
        return messages

    items = list(input_payload) if isinstance(input_payload, (list, tuple)) else [input_payload]
    for raw_item in items:
        item = _to_plain_item(raw_item)
        itype = item.get("type")

        if itype == "function_call":
            call_id = str(item.get("call_id") or "")
            name = str(item.get("name") or "")
            arguments = item.get("arguments")
            if not isinstance(arguments, str):
                arguments = json.dumps(arguments or {})
            tool_call = {
                "id": call_id,
                "type": "function",
                "function": {"name": name, "arguments": arguments},
            }
            if (
                messages
                and messages[-1].get("role") == "assistant"
                and isinstance(messages[-1].get("tool_calls"), list)
            ):
                messages[-1]["tool_calls"].append(tool_call)
            else:
                messages.append(
                    {"role": "assistant", "content": None, "tool_calls": [tool_call]}
                )
            continue

        if itype == "function_call_output":
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": str(item.get("call_id") or ""),
                    "content": str(item.get("output") or ""),
                }
            )
            continue

        role = str(item.get("role") or "user")
        content = _convert_content_parts(item.get("content", ""))
        messages.append({"role": role, "content": content})

    return messages


def _convert_tools(tools: list[dict[str, Any]] | None) -> list[dict[str, Any]] | None:
    """Translate Responses API function tool schemas into Chat Completions tool schemas."""
    if not tools:
        return None
    converted: list[dict[str, Any]] = []
    for tool in tools:
        if tool.get("type") == "function" and "function" in tool:
            converted.append(tool)
        elif tool.get("type") == "function":
            fn: dict[str, Any] = {"name": tool["name"]}
            if "description" in tool:
                fn["description"] = tool["description"]
            if "parameters" in tool:
                fn["parameters"] = tool["parameters"]
            converted.append({"type": "function", "function": fn})
        else:
            converted.append(tool)
    return converted


def _strip_json_fences(text: str) -> str:
    match = _JSON_FENCE.match(text)
    return match.group(1) if match else text


def _extract_reasoning_text(message: Any) -> str:
    for attr in ("reasoning_content", "reasoning"):
        val = getattr(message, attr, None)
        if isinstance(val, str) and val.strip():
            return val
    return ""


class _ChatCompletionsResponsesAdapter:
    """Implements client.responses.create(...) on top of client.chat.completions.create(...)."""

    def __init__(self, raw_client: OpenAI, provider_name: str = "nebius") -> None:
        self._raw = raw_client
        self._provider_name = provider_name

    def _invoke_with_retry(self, kwargs: dict[str, Any]) -> tuple[Any, dict[str, Any]]:
        last_exc: Exception | None = None
        for attempt in range(MAX_RETRIES + 1):
            try:
                completion = self._raw.chat.completions.create(**kwargs)
                headers = _parse_rate_limit_headers(getattr(completion, "_headers", None))
                return completion, headers
            except Exception as exc:
                status_code = getattr(exc, "status_code", None)
                if status_code not in (429, 529) or attempt >= MAX_RETRIES:
                    raise
                last_exc = exc
                resp = getattr(exc, "response", None)
                headers = _parse_rate_limit_headers(getattr(resp, "headers", None))
                delay = _retry_delay_seconds(int(status_code), attempt, headers)
                time.sleep(delay)
        assert last_exc is not None
        raise last_exc

    def create(
        self,
        *,
        model: str,
        input: Any,
        instructions: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        parallel_tool_calls: bool | None = None,
        text: dict[str, Any] | None = None,
        store: bool | None = None,  # unused in Chat Completions
        task_role: str | None = None,
        **extra: Any,
    ) -> _AdaptedResponse:
        messages = _convert_input_to_chat_messages(input, instructions=instructions)
        has_images = _messages_contain_images(messages)
        target_model = model
        if (
            self._provider_name == "nebius"
            and task_role
            and os.environ.get("NEBIUS_HYBRID_ROUTING", "on").strip().lower() != "off"
        ):
            target_model = select_nebius_model(
                task_role, has_images=has_images, default_model=model
            )

        kwargs: dict[str, Any] = {
            "model": target_model,
            "messages": messages,
        }
        converted_tools = _convert_tools(tools)
        if converted_tools:
            kwargs["tools"] = converted_tools
            if parallel_tool_calls is not None:
                kwargs["parallel_tool_calls"] = parallel_tool_calls

        json_mode = False
        if isinstance(text, dict):
            fmt = text.get("format")
            if isinstance(fmt, dict) and fmt.get("type") == "json_object":
                kwargs["response_format"] = {"type": "json_object"}
                json_mode = True

        if self._provider_name == "nebius" and task_role:
            thinking_cfg = resolve_thinking_config(task_role)
            for k, v in thinking_cfg.items():
                kwargs.setdefault(k, v)

        kwargs.update(extra)

        completion, rl_headers = self._invoke_with_retry(kwargs)
        choice = completion.choices[0] if getattr(completion, "choices", None) else None
        finish_reason = str(getattr(choice, "finish_reason", "") or "")

        # Guard against shared thinking+output max_tokens truncation (finish_reason == "length")
        if finish_reason == "length":
            current_max = int(kwargs.get("max_tokens") or DEFAULT_MAX_TOKENS)
            if current_max < EXPANDED_MAX_TOKENS:
                retry_kwargs = dict(kwargs)
                retry_kwargs["max_tokens"] = EXPANDED_MAX_TOKENS
                completion, rl_headers = self._invoke_with_retry(retry_kwargs)
                choice = completion.choices[0] if getattr(completion, "choices", None) else None
                finish_reason = str(getattr(choice, "finish_reason", "") or "")
            if finish_reason == "length":
                raise TruncatedResponseError(
                    f"Model {target_model} response truncated (finish_reason='length') even at "
                    f"max_tokens={kwargs.get('max_tokens', EXPANDED_MAX_TOKENS)}."
                )

        message = getattr(choice, "message", None)
        reasoning_text = _extract_reasoning_text(message)
        content_raw = getattr(message, "content", None) or ""
        if isinstance(content_raw, list):
            content_text = "".join(
                part.get("text", "") if isinstance(part, dict) else str(part)
                for part in content_raw
            )
        else:
            content_text = str(content_raw)
        if json_mode and content_text:
            content_text = _strip_json_fences(content_text)

        output_items: list[Any] = []
        if content_text:
            output_items.append(_AdaptedMessage(text=content_text))

        tool_calls = getattr(message, "tool_calls", None) or []
        for idx, tc in enumerate(tool_calls):
            fn = getattr(tc, "function", None)
            tc_id = getattr(tc, "id", None) or f"call_{idx}"
            tc_name = getattr(fn, "name", "") if fn is not None else ""
            tc_args = getattr(fn, "arguments", "{}") if fn is not None else "{}"
            output_items.append(
                _AdaptedFunctionCall(
                    call_id=str(tc_id),
                    name=str(tc_name),
                    arguments=str(tc_args or "{}"),
                )
            )

        raw_usage = getattr(completion, "usage", None)
        prompt_details = getattr(raw_usage, "prompt_tokens_details", None)
        completion_details = getattr(raw_usage, "completion_tokens_details", None)
        cached_tokens = int(getattr(prompt_details, "cached_tokens", 0) or 0)
        reasoning_tokens = int(getattr(completion_details, "reasoning_tokens", 0) or 0)
        usage = _AdaptedUsage(
            input_tokens=int(getattr(raw_usage, "prompt_tokens", 0) or 0),
            output_tokens=int(getattr(raw_usage, "completion_tokens", 0) or 0),
            total_tokens=int(getattr(raw_usage, "total_tokens", 0) or 0),
            cached_input_tokens=cached_tokens,
            reasoning_tokens=reasoning_tokens,
        )
        return _AdaptedResponse(
            output=output_items,
            output_text=content_text,
            usage=usage,
            model=str(getattr(completion, "model", target_model) or target_model),
            raw_response=completion,
            reasoning_text=reasoning_text,
            finish_reason=finish_reason,
            rate_limit_headers=rl_headers,
        )


class ChatCompletionsClient:
    """OpenAI SDK wrapper exposing client.responses.create() over Chat Completions."""

    uses_chat_completions: bool = True

    def __init__(self, raw_client: OpenAI, provider_name: str = "nebius") -> None:
        self._raw = raw_client
        self.provider_name = provider_name
        self.responses = _ChatCompletionsResponsesAdapter(
            raw_client, provider_name=provider_name
        )

    def __getattr__(self, name: str) -> Any:
        return getattr(self._raw, name)


# ---- Provider resolution & factory -------------------------------------------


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
        api_mode = os.environ.get("MODEL_API_MODE", "responses").strip().lower() or "responses"
        return ProviderPreset(
            name="custom",
            base_url=base_url,
            default_model=os.environ.get("MODEL_API_MODEL", "").strip() or "muse-spark-1.3",
            key_env_vars=("MODEL_API_KEY",),
            requires_api_key=True,
            api_mode=api_mode,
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


def make_client(provider_name: str | None = None) -> OpenAI | ChatCompletionsClient:
    """Return an OpenAI-compatible client configured for the selected MODEL_PROVIDER."""
    preset = resolve_provider(provider_name)
    key = _resolve_api_key(preset)
    base_url = os.environ.get("MODEL_API_BASE_URL", "").strip() or preset.base_url
    raw_client = OpenAI(
        api_key=key,
        base_url=base_url,
        max_retries=MAX_RETRIES,
        timeout=TIMEOUT_SECONDS,
    )
    mode_override = os.environ.get("MODEL_API_MODE", "").strip().lower()
    api_mode = mode_override or preset.api_mode
    if api_mode == "chat_completions":
        return ChatCompletionsClient(raw_client, provider_name=preset.name)
    return raw_client
