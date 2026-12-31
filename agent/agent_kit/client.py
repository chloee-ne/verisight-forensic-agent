"""Multi-provider OpenAI-compatible API client (Meta, Nebius, Gemini, OpenAI, Ollama, custom).

    from agent_kit.client import make_client
    client = make_client()
    response = client.responses.create(model="nvidia/Nemotron-3.5-Super-VL", input="Hello")
    print(response.output_text)

Configure via MODEL_PROVIDER (default: meta; set to nebius for Nebius Token Factory),
MODEL_API_KEY / NEBIUS_API_KEY, and optional MODEL_API_BASE_URL / MODEL_API_MODEL
overrides in agent/.env.

For providers that expose OpenAI Chat Completions rather than the OpenAI Responses API
(such as Nebius Token Factory at https://api.tokenfactory.nebius.com/v1/),
make_client() wraps the OpenAI SDK client in a ChatCompletionsClient adapter so the
entire VeriSight agent loop, multimodal document reader, and verification pipeline work
directly against Nebius Token Factory with zero third-party routers.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any

from openai import OpenAI

DEFAULT_BASE_URL = "https://api.meta.ai/v1"
NEBIUS_BASE_URL = "https://api.tokenfactory.nebius.com/v1/"
NEBIUS_DEFAULT_MODEL = "nvidia/Nemotron-3.5-Super-VL"
MAX_RETRIES = 4
TIMEOUT_SECONDS = 180

_JSON_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL | re.IGNORECASE)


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


# ---- Responses-API-to-Chat-Completions adapter (for Nebius Token Factory) ----


@dataclass
class _AdaptedUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0

    def model_dump(self, mode: str = "json", exclude_none: bool = True) -> dict[str, int]:
        return {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
        }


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


class _ChatCompletionsResponsesAdapter:
    """Implements client.responses.create(...) on top of client.chat.completions.create(...)."""

    def __init__(self, raw_client: OpenAI) -> None:
        self._raw = raw_client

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
        **extra: Any,
    ) -> _AdaptedResponse:
        messages = _convert_input_to_chat_messages(input, instructions=instructions)
        kwargs: dict[str, Any] = {
            "model": model,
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

        kwargs.update(extra)
        completion = self._raw.chat.completions.create(**kwargs)

        choice = completion.choices[0] if getattr(completion, "choices", None) else None
        message = getattr(choice, "message", None)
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
        usage = _AdaptedUsage(
            input_tokens=int(getattr(raw_usage, "prompt_tokens", 0) or 0),
            output_tokens=int(getattr(raw_usage, "completion_tokens", 0) or 0),
            total_tokens=int(getattr(raw_usage, "total_tokens", 0) or 0),
        )
        return _AdaptedResponse(
            output=output_items,
            output_text=content_text,
            usage=usage,
            model=str(getattr(completion, "model", model) or model),
            raw_response=completion,
        )


class ChatCompletionsClient:
    """OpenAI SDK wrapper exposing client.responses.create() over Chat Completions."""

    uses_chat_completions: bool = True

    def __init__(self, raw_client: OpenAI, provider_name: str = "nebius") -> None:
        self._raw = raw_client
        self.provider_name = provider_name
        self.responses = _ChatCompletionsResponsesAdapter(raw_client)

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
