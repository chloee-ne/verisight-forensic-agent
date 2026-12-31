"""Run settings read from the environment (./helper loads .env)."""

from __future__ import annotations

import os
from pathlib import Path

from .client import resolve_provider

_TRUE = {"on", "1", "true", "yes"}


def model_provider() -> str:
    """Configured model provider preset (meta, nebius, gemini, openai, ollama, custom)."""
    return resolve_provider().name


def model() -> str:
    """The model the agent talks to (MODEL_API_MODEL, or provider default)."""
    explicit = os.environ.get("MODEL_API_MODEL", "").strip()
    if explicit:
        return explicit
    return resolve_provider().default_model


def sam_model() -> str:
    """The segmentation model check_signatures uses (SAM_MODEL, default sam-3.1)."""
    return os.environ.get("SAM_MODEL") or "sam-3.1"


def tavily_api_key() -> str:
    """Configured Tavily API key (TAVILY_API_KEY) for live external verification."""
    return os.environ.get("TAVILY_API_KEY", "").strip()


def tavily_enabled() -> bool:
    """Enable the verify_external_source tool when TAVILY_API_KEY or TAVILY_ENABLED=on is set."""
    explicit = os.environ.get("TAVILY_ENABLED", "").strip().lower()
    if explicit:
        return explicit in _TRUE
    return bool(tavily_api_key())


def verification_enabled() -> bool:
    """Verification checks default to on; off is for controlled testing only."""
    return os.environ.get("VERIFICATION", "on").strip().lower() in _TRUE


def external_data_processing_authorized() -> bool:
    """True only when an operator explicitly enables external processing."""
    return os.environ.get("EXTERNAL_DATA_PROCESSING_AUTHORIZED", "off").strip().lower() in _TRUE


def case_approval_required() -> bool:
    """Per-case signed approvals default to required; off is only for isolated development."""
    return os.environ.get("CASE_APPROVAL_REQUIRED", "on").strip().lower() in _TRUE


def require_external_data_processing_authorized(
    root: Path | None = None,
    *,
    purpose: str = "investigation",
    document_ids: list[str] | None = None,
) -> dict | None:
    """Require the global operator gate and a current signed matter-level approval."""
    if not external_data_processing_authorized():
        raise PermissionError(
            "External case-data processing is disabled. Review your authority, client "
            "instructions, confidentiality/privilege status, provider terms, and data "
            "processing approvals; then set EXTERNAL_DATA_PROCESSING_AUTHORIZED=on only "
            "if disclosure to the configured external model provider is permitted."
        )
    if document_ids:
        if root is None:
            raise PermissionError(
                "A project root is required to check workspace-wide privilege flags before processing."
            )
        from .case_record import CaseError, assert_no_active_privilege_flags

        try:
            assert_no_active_privilege_flags(Path(root), document_ids)
        except CaseError as error:
            raise PermissionError(str(error)) from error

    if case_approval_required():
        if root is None:
            raise PermissionError(
                "A project root is required to verify the signed case approval. "
                "Use the supported VeriSight command rather than calling the remote API directly."
            )
        from .case_approval import verify_case_approval

        return verify_case_approval(
            Path(root), purpose=purpose, document_ids=document_ids
        )
    return None


def case_dir(root: Path) -> Path:
    """The case folder (CASE_DIR, absolute or relative to the agent folder)."""
    value = os.environ.get("CASE_DIR", "").strip()
    if not value:
        raise RuntimeError("CASE_DIR is not set: point it at a case folder in .env")
    path = Path(value).expanduser()
    return path if path.is_absolute() else (Path(root) / path).resolve()
