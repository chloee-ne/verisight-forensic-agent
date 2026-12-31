"""verify_external_source: Live external legal, regulatory, and financial verification via Tavily API.

Calls Tavily REST endpoints directly using httpx (no extra SDK dependency):
  - POST https://api.tavily.com/search  (targeted public web/finance/news search)
  - POST https://api.tavily.com/extract (structured markdown extraction from authoritative URLs)

Human-in-the-Loop (HITL) Privacy Control & Audit Trail:
  - Keyword filters cannot reliably prevent private case prose from leaking to external web search.
  - By default (TAVILY_REQUIRE_QUERY_APPROVAL=on), every exact query and URL must be approved by a
    human reviewer before any request is sent to Tavily. Unapproved calls pause with
    status="needs_input" and record the pending request in
    workspace/runs/<run_id>/pending_external_queries.jsonl.
  - Basic local sanity checks also run on both queries and URLs (length cap, flagged/internal
    document IDs, obvious confidentiality markers, and email/SSN patterns).
  - Every executed external call is logged in workspace/runs/<run_id>/external_verifications.jsonl.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, TYPE_CHECKING
from urllib.parse import unquote, urlparse

import httpx

from .. import settings
from ..identity import reviewer_auth_required

if TYPE_CHECKING:
    from . import Context

TAVILY_SEARCH_URL = "https://api.tavily.com/search"
TAVILY_EXTRACT_URL = "https://api.tavily.com/extract"
DEFAULT_TIMEOUT_SECONDS = 30.0
MAX_QUERY_CHARS = 400
MAX_EXTRACT_URLS = 5
MAX_EXCERPT_CHARS = 1800
_TRUE = {"on", "1", "true", "yes"}

DEFINITION = {
    "type": "function",
    "name": "verify_external_source",
    "description": (
        "Verify public external legal, statutory, regulatory, or corporate facts using "
        "Tavily Search (POST https://api.tavily.com/search) and/or Tavily Extract "
        "(POST https://api.tavily.com/extract). Use ONLY for public reference facts "
        "(such as statutory pre-judgment interest rates, GAAP/ASC standards, public SEC "
        "filings, or corporate status). By default, every query and URL requires human "
        "approval before transmission."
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

_CONFIDENTIAL_TERMS_RE = re.compile(
    r"\b(confidential|privileged|attorney[- ]client|work[- ]product|"
    r"settlement\s+offer|internal\s+memo|without\s+prejudice|"
    r"do\s+not\s+distribute|non[- ]disclosure|nda|trade\s+secret)\b",
    re.IGNORECASE,
)
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")


def query_approval_required() -> bool:
    """Require human approval of every external query/URL by default."""
    # Fail closed: only an explicit "off" disables approval (typos keep it on).
    return os.environ.get("TAVILY_REQUIRE_QUERY_APPROVAL", "on").strip().lower() != "off"


def _approval_fingerprint(mode: str, query: str, urls: list[str]) -> str:
    payload = json.dumps(
        {"mode": mode, "query": query.strip(), "urls": [u.strip() for u in urls]},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def approve_external_query(
    root: Path,
    run_id: str,
    *,
    mode: str,
    query: str = "",
    urls: list[str] | None = None,
    reviewer: str = "human-reviewer",
) -> str:
    """Record explicit human approval for an exact external query/URL tuple."""
    target_urls = list(urls or [])
    fp = _approval_fingerprint(mode, query, target_urls)
    run_dir = Path(root) / "workspace" / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    path = run_dir / "approved_external_queries.json"
    approved: dict[str, Any] = {}
    if path.is_file():
        try:
            approved = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            approved = {}
    approved[fp] = {
        "mode": mode,
        "query": query.strip(),
        "urls": target_urls,
        "reviewer": reviewer,
        "approved_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    path.write_text(json.dumps(approved, indent=2, ensure_ascii=False), encoding="utf-8")
    return fp


def _is_query_approved(root: Path, run_id: str, mode: str, query: str, urls: list[str]) -> bool:
    path = Path(root) / "workspace" / "runs" / run_id / "approved_external_queries.json"
    if not path.is_file():
        return False
    try:
        approved = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return False
    return _approval_fingerprint(mode, query, urls) in approved


def _ask_at_terminal(mode: str, query: str, urls: list[str]) -> bool:
    """Show the exact request to a person at the terminal. Anything but 'y' refuses.

    Not offered without a terminal, or when reviewers must be authenticated.
    """
    if not (sys.stdin.isatty() and sys.stdout.isatty()) or reviewer_auth_required():
        return False
    print(f"\nTavily request awaiting approval ({mode})")
    if query:
        print(f"  query: {query!r}")
    for url in urls:
        print(f"  url:   {url!r}")
    try:
        return input("Send this to Tavily? [y/N] ").strip().lower() == "y"
    except (EOFError, KeyboardInterrupt):
        return False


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


def _append_jsonl(root: Path, run_id: str, filename: str, entry: dict[str, Any]) -> None:
    run_dir = Path(root) / "workspace" / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    log_path = run_dir / filename
    record = {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        **entry,
    }
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def _check_text_sanity(ctx: Context, text: str, *, label: str) -> str | None:
    """Basic local sanity checks on query text or decoded URL strings.

    Note: Heuristic filters are defense-in-depth only; human query/URL approval
    (TAVILY_REQUIRE_QUERY_APPROVAL=on) is the primary confidentiality control.
    """
    decoded = unquote(text)
    lowered = decoded.lower()
    flagged_ids = list((ctx.case.data.get("privileged") or {}).keys())
    for doc_id in flagged_ids:
        if doc_id and doc_id.lower() in lowered:
            return (
                f"Refused: {label} references flagged/privileged document ID {doc_id!r}. "
                "Never send privileged case identifiers to external search."
            )
    fact_doc_ids = {
        str(f.get("document_id", "")).strip()
        for f in (ctx.case.data.get("facts") or [])
        if isinstance(f, dict) and f.get("document_id")
    }
    for doc_id in sorted(fact_doc_ids):
        if doc_id and doc_id.lower() in lowered:
            return (
                f"Refused: {label} references internal case document ID {doc_id!r}. "
                "External search is restricted to public legal, regulatory, and corporate facts."
            )
    match = _CONFIDENTIAL_TERMS_RE.search(decoded)
    if match:
        return (
            f"Refused: {label} contains sensitive/confidential marker {match.group(0)!r}."
        )
    if _EMAIL_RE.search(decoded) or _SSN_RE.search(decoded):
        return f"Refused: {label} contains personal contact or identifier data (email/SSN)."
    return None


def _check_query_privacy(ctx: Context, query: str) -> str | None:
    if len(query) > MAX_QUERY_CHARS:
        return (
            f"External verification query exceeds {MAX_QUERY_CHARS} characters. "
            "Keep queries concise and limited to public legal, regulatory, or corporate facts."
        )
    return _check_text_sanity(ctx, query, label="query")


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

    query = str(args.get("query") or "").strip()
    raw_urls = args.get("urls")
    validated_urls: list[str] = []

    if mode in ("search", "search_and_extract"):
        if not query:
            return {"error": f"mode={mode!r} requires a non-empty public 'query'"}
        privacy_error = _check_query_privacy(ctx, query)
        if privacy_error:
            return {"error": privacy_error}

    if mode == "extract" or (mode == "search_and_extract" and isinstance(raw_urls, list) and raw_urls):
        if not isinstance(raw_urls, list):
            return {"error": "mode='extract' requires a list of 'urls'"}
        try:
            validated_urls = _validate_public_urls(raw_urls)
        except ValueError as exc:
            return {"error": str(exc)}
        for url in validated_urls:
            url_err = _check_text_sanity(ctx, url, label="URL")
            if url_err:
                return {"error": url_err}

    approved = not query_approval_required() or _is_query_approved(
        ctx.root, ctx.run_id, mode, query, validated_urls
    )
    if not approved and _ask_at_terminal(mode, query, validated_urls):
        approve_external_query(
            ctx.root, ctx.run_id, mode=mode, query=query,
            urls=validated_urls, reviewer="terminal-user",
        )
        approved = True
    if not approved:
        fingerprint = _approval_fingerprint(mode, query, validated_urls)
        _append_jsonl(
            ctx.root,
            ctx.run_id,
            "pending_external_queries.jsonl",
            {
                "fingerprint": fingerprint,
                "mode": mode,
                "query": query,
                "urls": validated_urls,
            },
        )
        return {
            "status": "needs_input",
            "approval_required": True,
            "fingerprint": fingerprint,
            "pending_mode": mode,
            "pending_query": query,
            "pending_urls": validated_urls,
            "error": (
                "Human review is required before sending this external query/URL to Tavily "
                "(TAVILY_REQUIRE_QUERY_APPROVAL=on). Approve the exact query/URL via "
                "approve_external_query() or set TAVILY_REQUIRE_QUERY_APPROVAL=off only "
                "for non-confidential synthetic testing."
            ),
        }

    out: dict[str, Any] = {"provider": "tavily", "mode": mode}
    cited_urls: list[str] = []

    try:
        if mode in ("search", "search_and_extract"):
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
            target_urls = validated_urls if validated_urls else cited_urls[:2]
            if target_urls:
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

    _append_jsonl(
        ctx.root,
        ctx.run_id,
        "external_verifications.jsonl",
        {
            "provider": "tavily",
            "mode": mode,
            "query": query,
            "cited_urls": cited_urls,
        },
    )
    out["cited_urls"] = cited_urls
    out["note"] = (
        "External web sources are supplemental public context only; internal case "
        "findings must still be grounded in verified case documents."
    )
    return out
