"""verify_external_source: Live external legal, regulatory, and financial verification via Tavily API.

Calls Tavily REST endpoints directly using httpx (no extra SDK dependency):
  - POST https://api.tavily.com/search   (targeted public web/finance/news search + domain allowlist)
  - POST https://api.tavily.com/extract  (structured markdown extraction from authoritative URLs)
  - POST https://api.tavily.com/research (multi-step cited research report with SSE streaming)
  - GET  https://api.tavily.com/usage    (live account & project credit accounting)

Human-in-the-Loop (HITL) Privacy Control & Audit Trail:
  - By default (TAVILY_REQUIRE_QUERY_APPROVAL=on), every exact query and URL must be approved by a
    human reviewer before any request is sent to Tavily.
  - Every executed call passes include_usage=True plus X-Project-ID / X-Session-Id headers and
    logs exact credit consumption into workspace/runs/<run_id>/external_verifications.jsonl.
  - HTTP 432 (plan limit exhausted) and HTTP 433 (pay-as-you-go cap reached) fail fast without
    blind retries.
  - Zero-result searches are recorded as first-class structured evidence
    (evidence_status="verified_no_public_match") rather than null.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Callable, TYPE_CHECKING
from urllib.parse import unquote, urlparse

import httpx

from .. import settings
from ..identity import reviewer_auth_required

if TYPE_CHECKING:
    from . import Context

TAVILY_SEARCH_URL = "https://api.tavily.com/search"
TAVILY_EXTRACT_URL = "https://api.tavily.com/extract"
TAVILY_RESEARCH_URL = "https://api.tavily.com/research"
TAVILY_USAGE_URL = "https://api.tavily.com/usage"
DEFAULT_TIMEOUT_SECONDS = 30.0
RESEARCH_TIMEOUT_SECONDS = 120.0
MAX_QUERY_CHARS = 400
MAX_EXTRACT_URLS = 5
MAX_EXCERPT_CHARS = 1800
MAX_INCLUDE_DOMAINS = 300
MAX_EXCLUDE_DOMAINS = 150
_TRUE = {"on", "1", "true", "yes"}

DEFAULT_AUTHORITATIVE_DOMAINS: tuple[str, ...] = (
    "delcode.delaware.gov",
    "federalreserve.gov",
    "sec.gov",
    "law.cornell.edu",
    "irs.gov",
    "supremecourt.gov",
    "uscourts.gov",
    "govinfo.gov",
)


class TavilyQuotaError(RuntimeError):
    """Fail-fast error for HTTP 432 (plan credit limit) or HTTP 433 (PAYG cap)."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code


DEFINITION = {
    "type": "function",
    "name": "verify_external_source",
    "description": (
        "Verify public external legal, statutory, regulatory, or corporate facts using "
        "Tavily Search (POST https://api.tavily.com/search), Tavily Extract "
        "(POST https://api.tavily.com/extract), or Tavily Research "
        "(POST https://api.tavily.com/research, model='mini' with SSE streaming). "
        "Use ONLY for public reference facts (such as statutory pre-judgment interest rates, "
        "GAAP/ASC standards, public SEC filings, or corporate status). By default, every query "
        "and URL requires human approval before transmission."
    ),
    "parameters": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "mode": {
                "type": "string",
                "enum": ["search", "extract", "search_and_extract", "research"],
                "description": (
                    "'search' calls Tavily /search; 'extract' calls Tavily /extract on "
                    "supplied URLs; 'search_and_extract' searches first then extracts "
                    "the top authoritative URL(s); 'research' runs multi-step cited research."
                ),
            },
            "query": {
                "type": "string",
                "description": (
                    "Concise public research query (required for 'search', "
                    "'search_and_extract', and 'research'; max 400 chars; no confidential case text)."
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
            "include_domains": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Optional allowlist of authoritative domains (up to 300).",
            },
            "exclude_domains": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Optional denylist of domains to exclude (up to 150).",
            },
            "prefer_authoritative_domains": {
                "type": "boolean",
                "description": (
                    "If true, restrict search to primary statutory/regulatory domains "
                    "(.gov, federalreserve.gov, sec.gov, law.cornell.edu)."
                ),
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
    """Show the exact request to a person at the terminal. Anything but 'y' refuses."""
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


def _tavily_headers(
    api_key: str,
    *,
    project_id: str | None = None,
    session_id: str | None = None,
) -> dict[str, str]:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    pid = (project_id or os.environ.get("CASE_ID") or "").strip()
    if pid:
        headers["X-Project-ID"] = pid
    if session_id:
        headers["X-Session-Id"] = session_id
    return headers


def _check_tavily_status(response: Any) -> None:
    status_code = getattr(response, "status_code", 200)
    if status_code == 432:
        raise TavilyQuotaError(
            432,
            "Tavily HTTP 432: Current plan credit limit exhausted. Top up credits before retrying.",
        )
    if status_code == 433:
        raise TavilyQuotaError(
            433,
            "Tavily HTTP 433: Pay-as-you-go monthly spending cap reached. Increase cap in Tavily console.",
        )
    response.raise_for_status()


def _extract_credits(data: dict[str, Any]) -> int:
    usage = data.get("usage")
    if isinstance(usage, dict) and usage.get("credits") is not None:
        try:
            return int(usage["credits"])
        except (TypeError, ValueError):
            return 0
    return 0


def tavily_usage(
    *,
    api_key: str,
    project_id: str | None = None,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Query GET https://api.tavily.com/usage for live credit accounting."""
    headers = _tavily_headers(api_key, project_id=project_id)
    response = httpx.get(TAVILY_USAGE_URL, headers=headers, timeout=timeout)
    _check_tavily_status(response)
    data = response.json()
    return {"endpoint": TAVILY_USAGE_URL, "usage": data}


def tavily_search(
    query: str,
    *,
    api_key: str,
    topic: str = "general",
    search_depth: str = "basic",
    max_results: int = 5,
    include_answer: bool = True,
    include_domains: list[str] | None = None,
    exclude_domains: list[str] | None = None,
    project_id: str | None = None,
    session_id: str | None = None,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Call Tavily Search REST API directly (POST https://api.tavily.com/search)."""
    headers = _tavily_headers(api_key, project_id=project_id, session_id=session_id)
    payload: dict[str, Any] = {
        "query": query,
        "topic": topic,
        "search_depth": search_depth,
        "max_results": max(1, min(10, int(max_results))),
        "include_answer": include_answer,
        "include_usage": True,
    }
    if include_domains:
        payload["include_domains"] = [str(d).strip() for d in include_domains[:MAX_INCLUDE_DOMAINS] if str(d).strip()]
    if exclude_domains:
        payload["exclude_domains"] = [str(d).strip() for d in exclude_domains[:MAX_EXCLUDE_DOMAINS] if str(d).strip()]

    response = httpx.post(
        TAVILY_SEARCH_URL,
        headers=headers,
        json=payload,
        timeout=timeout,
    )
    _check_tavily_status(response)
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
    credits_used = _extract_credits(data)
    return {
        "endpoint": TAVILY_SEARCH_URL,
        "query": query,
        "answer": data.get("answer") or "",
        "results": results,
        "evidence_status": "matched" if results else "verified_no_public_match",
        "credits_used": credits_used,
    }


def tavily_extract(
    urls: list[str],
    *,
    api_key: str,
    extract_depth: str = "basic",
    format: str = "markdown",
    project_id: str | None = None,
    session_id: str | None = None,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Call Tavily Extract REST API directly (POST https://api.tavily.com/extract)."""
    headers = _tavily_headers(api_key, project_id=project_id, session_id=session_id)
    payload = {
        "urls": urls,
        "extract_depth": extract_depth,
        "format": format,
        "include_usage": True,
    }
    response = httpx.post(
        TAVILY_EXTRACT_URL,
        headers=headers,
        json=payload,
        timeout=timeout,
    )
    _check_tavily_status(response)
    data = response.json()
    extracted = [
        {
            "url": str(item.get("url", "")),
            "raw_content": str(item.get("raw_content", ""))[:MAX_EXCERPT_CHARS],
        }
        for item in (data.get("results") or [])
    ]
    credits_used = _extract_credits(data)
    return {
        "endpoint": TAVILY_EXTRACT_URL,
        "extracted": extracted,
        "failed_results": data.get("failed_results") or [],
        "credits_used": credits_used,
    }


def tavily_research_stream(
    query: str,
    *,
    api_key: str,
    model: str = "mini",
    project_id: str | None = None,
    session_id: str | None = None,
    on_event: Callable[[dict[str, Any]], None] | None = None,
    timeout: float = RESEARCH_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """Call POST https://api.tavily.com/research (model='mini') with SSE streaming progress."""
    headers = _tavily_headers(api_key, project_id=project_id, session_id=session_id)
    headers["Accept"] = "text/event-stream"
    payload = {
        "input": query,
        "model": model,
        "stream": True,
        "include_usage": True,
    }
    chunks: list[str] = []
    sources: list[dict[str, Any]] = []
    credits_used = 0
    events_seen = 0

    with httpx.stream(
        "POST",
        TAVILY_RESEARCH_URL,
        headers=headers,
        json=payload,
        timeout=timeout,
    ) as response:
        _check_tavily_status(response)
        for line in response.iter_lines():
            if not line or not line.startswith("data:"):
                continue
            raw_data = line[len("data:") :].strip()
            if not raw_data or raw_data == "[DONE]":
                continue
            try:
                event = json.loads(raw_data)
            except ValueError:
                continue
            events_seen += 1
            if on_event is not None:
                on_event(event)
            if isinstance(event.get("content"), str):
                chunks.append(event["content"])
            elif isinstance(event.get("delta"), str):
                chunks.append(event["delta"])
            if isinstance(event.get("sources"), list):
                sources = event["sources"]
            c = _extract_credits(event)
            if c:
                credits_used = c

    return {
        "endpoint": TAVILY_RESEARCH_URL,
        "model": model,
        "query": query,
        "report": "".join(chunks)[: MAX_EXCERPT_CHARS * 4],
        "sources": sources,
        "events_seen": events_seen,
        "credits_used": credits_used,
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
    """Basic local sanity checks on query text or decoded URL strings."""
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
    if mode not in ("search", "extract", "search_and_extract", "research"):
        return {
            "error": "mode must be one of: 'search', 'extract', 'search_and_extract', 'research'"
        }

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

    include_domains = args.get("include_domains")
    if args.get("prefer_authoritative_domains") and not include_domains:
        include_domains = list(DEFAULT_AUTHORITATIVE_DOMAINS)
    exclude_domains = args.get("exclude_domains")

    query = str(args.get("query") or "").strip()
    raw_urls = args.get("urls")
    validated_urls: list[str] = []

    if mode in ("search", "search_and_extract", "research"):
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
    total_credits = 0
    project_id = os.environ.get("CASE_ID", "").strip() or ctx.run_id

    try:
        if mode in ("search", "search_and_extract"):
            search_res = tavily_search(
                query,
                api_key=api_key,
                topic=topic,
                search_depth=search_depth,
                max_results=max_results,
                include_domains=include_domains,
                exclude_domains=exclude_domains,
                project_id=project_id,
                session_id=ctx.run_id,
            )
            out["search"] = search_res
            out["evidence_status"] = search_res["evidence_status"]
            total_credits += int(search_res.get("credits_used") or 0)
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
                    project_id=project_id,
                    session_id=ctx.run_id,
                )
                out["extract"] = extract_res
                total_credits += int(extract_res.get("credits_used") or 0)
                for item in extract_res.get("extracted", []):
                    if item.get("url") and item["url"] not in cited_urls:
                        cited_urls.append(item["url"])

        if mode == "research":
            research_res = tavily_research_stream(
                query,
                api_key=api_key,
                model="mini",
                project_id=project_id,
                session_id=ctx.run_id,
            )
            out["research"] = research_res
            total_credits += int(research_res.get("credits_used") or 0)
            for src in research_res.get("sources") or []:
                url = src.get("url") if isinstance(src, dict) else None
                if url and url not in cited_urls:
                    cited_urls.append(url)

    except TavilyQuotaError as exc:
        return {
            "error": str(exc),
            "quota_exhausted": True,
            "http_status": exc.status_code,
        }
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
            "credits_used": total_credits,
            "evidence_status": out.get("evidence_status", "matched" if cited_urls else "verified_no_public_match"),
            "project_id": project_id,
        },
    )
    out["cited_urls"] = cited_urls
    out["credits_used"] = total_credits
    out["note"] = (
        "External web sources are supplemental public context only; internal case "
        "findings must still be grounded in verified case documents."
    )
    return out
