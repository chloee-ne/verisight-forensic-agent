"""verify_external_source: Live external legal, regulatory, and financial verification via Tavily API.

Calls Tavily REST endpoints directly using httpx (no extra SDK dependency):
  - POST https://api.tavily.com/search  (targeted public web/finance/news search)
  - POST https://api.tavily.com/extract (structured markdown extraction from authoritative URLs)

Privacy & Audit Guardrails:
  - Never send confidential case text or flagged/privileged document IDs to external search.
  - Enforces concise public-reference queries (<= 400 characters).
  - Appends every external query and returned citation URL to
    workspace/runs/<run_id>/external_verifications.jsonl for forensic auditability.
"""

from __future__ import annotations

import datetime
import json
import re
from pathlib import Path
from typing import Any, TYPE_CHECKING
from urllib.parse import urlparse

import httpx

from .. import settings

if TYPE_CHECKING:
    from . import Context

TAVILY_SEARCH_URL = "https://api.tavily.com/search"
TAVILY_EXTRACT_URL = "https://api.tavily.com/extract"
DEFAULT_TIMEOUT_SECONDS = 30.0
MAX_QUERY_CHARS = 400
MAX_EXTRACT_URLS = 5
MAX_EXCERPT_CHARS = 1800

DEFINITION = {
    "type": "function",
    "name": "verify_external_source",
    "description": (
        "Verify public external legal, statutory, regulatory, or corporate facts using "
        "Tavily Search (POST https://api.tavily.com/search) and/or Tavily Extract "
        "(POST https://api.tavily.com/extract). Use ONLY for public reference facts "
        "(such as statutory pre-judgment interest rates, GAAP/ASC standards, public SEC "
        "filings, or corporate status). NEVER include confidential case text, private "
        "client data, or privileged document contents in the query."
    ),
    "parameters": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "mode": {
                "type": "string",
                "enum": ["search", "extract", "search_and_extract"],
                "description": (
                    "'search' calls Tavily /search; 'extract' calls Tavily /extract on "
                    "supplied URLs; 'search_and_extract' searches first then extracts "
                    "the top authoritative URL(s)."
                ),
            },
            "query": {
                "type": "string",
                "description": (
                    "Concise public research query (required for 'search' and "
                    "'search_and_extract'; max 400 chars; no confidential case text)."
                ),
            },
            "urls": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "Public http(s) URLs to extract (required for 'extract'; max 5 URLs)."
                ),
            },
            "topic": {
                "type": "string",
                "enum": ["general", "news", "finance"],
                "description": "Tavily search topic (default: 'general').",
            },
            "search_depth": {
                "type": "string",
                "enum": ["basic", "advanced"],
                "description": "Tavily search depth (default: 'basic').",
            },
            "max_results": {
                "type": "integer",
                "description": "Maximum search results to return (1-10, default: 5).",
            },
            "extract_depth": {
                "type": "string",
                "enum": ["basic", "advanced"],
                "description": "Tavily extract depth (default: 'basic').",
            },
        },
        "required": ["mode"],
    },
}


def _validate_public_urls(urls: list[Any]) -> list[str]:
    cleaned: list[str] = []
    for raw in urls:
        url = str(raw).strip()
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError(f"Invalid public URL for Tavily extract: {url!r}")
        cleaned.append(url)
    if not cleaned:
        raise ValueError("At least one valid http(s) URL is required for Tavily extract.")
    if len(cleaned) > MAX_EXTRACT_URLS:
        raise ValueError(f"Tavily extract supports at most {MAX_EXTRACT_URLS} URLs per call.")
    return cleaned


def tavily_search(
    query: str,
    *,
    api_key: str,
    topic: str = "general",
    search_depth: str = "basic",
    max_results: int = 5,
    include_answer: bool = True,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Call Tavily Search REST API directly (POST https://api.tavily.com/search)."""
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "query": query,
        "topic": topic,
        "search_depth": search_depth,
        "max_results": max(1, min(10, int(max_results))),
        "include_answer": include_answer,
    }
    response = httpx.post(
        TAVILY_SEARCH_URL,
        headers=headers,
        json=payload,
        timeout=timeout,
    )
    response.raise_for_status()
    data = response.json()
    results = [
        {
            "title": str(item.get("title", "")),
            "url": str(item.get("url", "")),
            "score": item.get("score"),
            "content": str(item.get("content", ""))[:MAX_EXCERPT_CHARS],
        }
        for item in (data.get("results") or [])
    ]
    return {
        "endpoint": TAVILY_SEARCH_URL,
        "query": query,
        "answer": data.get("answer") or "",
        "results": results,
    }


def tavily_extract(
    urls: list[str],
    *,
    api_key: str,
    extract_depth: str = "basic",
    format: str = "markdown",
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Call Tavily Extract REST API directly (POST https://api.tavily.com/extract)."""
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "urls": urls,
        "extract_depth": extract_depth,
        "format": format,
    }
    response = httpx.post(
        TAVILY_EXTRACT_URL,
        headers=headers,
        json=payload,
        timeout=timeout,
    )
    response.raise_for_status()
    data = response.json()
    extracted = [
        {
            "url": str(item.get("url", "")),
            "raw_content": str(item.get("raw_content", ""))[:MAX_EXCERPT_CHARS],
        }
        for item in (data.get("results") or [])
    ]
    return {
        "endpoint": TAVILY_EXTRACT_URL,
        "extracted": extracted,
        "failed_results": data.get("failed_results") or [],
    }


def _append_audit_log(root: Path, run_id: str, entry: dict[str, Any]) -> None:
    run_dir = Path(root) / "workspace" / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    log_path = run_dir / "external_verifications.jsonl"
    record = {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        **entry,
    }
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


_CONFIDENTIAL_TERMS_RE = re.compile(
    r"\b(confidential|privileged|attorney[- ]client|work[- ]product|"
    r"settlement\s+offer|internal\s+memo|without\s+prejudice|"
    r"do\s+not\s+distribute|non[- ]disclosure|nda|trade\s+secret)\b",
    re.IGNORECASE,
)
_CURRENCY_AMOUNT_RE = re.compile(r"(?:\$|\bUSD\s*)\d[\d,]*(?:\.\d+)?(?:\s*[kKmMbB])?\b")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")


def _check_query_privacy(ctx: Context, query: str) -> str | None:
    """Reject queries that appear to leak case IDs, confidential terms, amounts, or PII."""
    if len(query) > MAX_QUERY_CHARS:
        return (
            f"External verification query exceeds {MAX_QUERY_CHARS} characters. "
            "Keep queries concise and limited to public legal, regulatory, or corporate facts."
        )
    lowered = query.lower()
    flagged_ids = list((ctx.case.data.get("privileged") or {}).keys())
    for doc_id in flagged_ids:
        if doc_id and doc_id.lower() in lowered:
            return (
                f"Refused: query references flagged/privileged document ID {doc_id!r}. "
                "Never send privileged case identifiers or text to external search."
            )
    fact_doc_ids = {
        str(f.get("document_id", "")).strip()
        for f in (ctx.case.data.get("facts") or [])
        if isinstance(f, dict) and f.get("document_id")
    }
    for doc_id in sorted(fact_doc_ids):
        if doc_id and doc_id.lower() in lowered:
            return (
                f"Refused: query references internal case document ID {doc_id!r}. "
                "External search is restricted to public legal, regulatory, and corporate facts."
            )
    match = _CONFIDENTIAL_TERMS_RE.search(query)
    if match:
        return (
            f"Refused: query contains sensitive/confidential marker {match.group(0)!r}. "
            "Never send confidential settlement, privilege, or internal memo text to external search."
        )
    if _CURRENCY_AMOUNT_RE.search(query):
        return (
            "Refused: query contains a specific dollar/currency figure. "
            "Keep private dispute amounts local and query only public statutes, rates, or standards."
        )
    if _EMAIL_RE.search(query) or _SSN_RE.search(query):
        return (
            "Refused: query contains personal contact or identifier data (email/SSN). "
            "Never send personal data to external search."
        )
    return None


def run(ctx: Context, args: dict[str, Any]) -> dict[str, Any]:
    api_key = settings.tavily_api_key()
    if not api_key:
        return {
            "error": (
                "TAVILY_API_KEY is not configured. Add TAVILY_API_KEY to agent/.env "
                "to enable live external verification via Tavily."
            )
        }

    mode = str(args.get("mode", "")).strip().lower()
    if mode not in ("search", "extract", "search_and_extract"):
        return {"error": "mode must be one of: 'search', 'extract', 'search_and_extract'"}

    topic = str(args.get("topic") or "general").strip().lower()
    if topic not in ("general", "news", "finance"):
        topic = "general"
    search_depth = str(args.get("search_depth") or "basic").strip().lower()
    if search_depth not in ("basic", "advanced"):
        search_depth = "basic"
    extract_depth = str(args.get("extract_depth") or "basic").strip().lower()
    if extract_depth not in ("basic", "advanced"):
        extract_depth = "basic"
    max_results = int(args.get("max_results") or 5)

    out: dict[str, Any] = {"provider": "tavily", "mode": mode}
    cited_urls: list[str] = []

    try:
        if mode in ("search", "search_and_extract"):
            query = str(args.get("query") or "").strip()
            if not query:
                return {"error": f"mode={mode!r} requires a non-empty public 'query'"}
            privacy_error = _check_query_privacy(ctx, query)
            if privacy_error:
                return {"error": privacy_error}

            search_res = tavily_search(
                query,
                api_key=api_key,
                topic=topic,
                search_depth=search_depth,
                max_results=max_results,
            )
            out["search"] = search_res
            cited_urls.extend(
                r["url"] for r in search_res.get("results", []) if r.get("url")
            )

        if mode in ("extract", "search_and_extract"):
            raw_urls = args.get("urls")
            if mode == "extract":
                if not isinstance(raw_urls, list):
                    return {"error": "mode='extract' requires a list of 'urls'"}
                target_urls = _validate_public_urls(raw_urls)
            else:
                if isinstance(raw_urls, list) and raw_urls:
                    target_urls = _validate_public_urls(raw_urls)
                else:
                    target_urls = cited_urls[:2]
                if not target_urls:
                    return out

            extract_res = tavily_extract(
                target_urls,
                api_key=api_key,
                extract_depth=extract_depth,
            )
            out["extract"] = extract_res
            for item in extract_res.get("extracted", []):
                if item.get("url") and item["url"] not in cited_urls:
                    cited_urls.append(item["url"])

    except httpx.HTTPStatusError as exc:
        return {
            "error": (
                f"Tavily API returned HTTP {exc.response.status_code}: "
                f"{exc.response.text[:300]}"
            )
        }
    except (httpx.HTTPError, ValueError) as exc:
        return {"error": f"Tavily external verification failed: {exc}"}

    _append_audit_log(
        ctx.root,
        ctx.run_id,
        {
            "provider": "tavily",
            "mode": mode,
            "query": args.get("query") or "",
            "cited_urls": cited_urls,
        },
    )
    out["cited_urls"] = cited_urls
    out["note"] = (
        "External web sources are supplemental public context only; internal case "
        "findings must still be grounded in verified case documents."
    )
    return out
