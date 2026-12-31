#!/usr/bin/env python3
"""Live smoke test for the VeriSight Nebius AI Builder Hackathon stack.

Verifies:
  1. Tavily Search (POST https://api.tavily.com/search) & Extract (POST https://api.tavily.com/extract)
     for live statutory / regulatory cross-checks when TAVILY_API_KEY is configured.
  2. Direct Nebius Token Factory API (https://api.tokenfactory.nebius.com/v1/) with
     NVIDIA Nemotron 3.5 Super VL (nvidia/Nemotron-3.5-Super-VL) when NEBIUS_API_KEY is configured,
     including a real multimodal vision check on a synthetic case document page image.

Usage:
    python agent/scripts/verify_hackathon_stack.py
    python agent/scripts/verify_hackathon_stack.py --query "New York CPLR 5004 statutory prejudgment interest rate"
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
AGENT_DIR = REPO_ROOT / "agent"
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))

from agent_kit import client as api_client
from agent_kit.tools import verify_external_source


def _load_dotenv(env_path: Path) -> None:
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and value and key not in os.environ:
            os.environ[key] = value


def check_tavily(query: str) -> dict:
    api_key = os.environ.get("TAVILY_API_KEY", "").strip()
    if not api_key:
        return {"status": "skipped", "reason": "TAVILY_API_KEY not set"}

    search_res = verify_external_source.tavily_search(
        query,
        api_key=api_key,
        topic="general",
        search_depth="basic",
        max_results=3,
        include_answer=True,
    )
    top_urls = [r["url"] for r in search_res.get("results", []) if r.get("url")][:1]
    extract_res = (
        verify_external_source.tavily_extract(top_urls, api_key=api_key, extract_depth="basic")
        if top_urls
        else {"endpoint": verify_external_source.TAVILY_EXTRACT_URL, "extracted": []}
    )
    return {
        "status": "ok",
        "search_endpoint": search_res["endpoint"],
        "extract_endpoint": extract_res["endpoint"],
        "answer_preview": (search_res.get("answer") or "")[:240],
        "results_count": len(search_res.get("results", [])),
        "top_urls": [r["url"] for r in search_res.get("results", [])],
        "extracted_count": len(extract_res.get("extracted", [])),
    }


def check_nebius_nemotron() -> dict:
    api_key = (
        os.environ.get("NEBIUS_API_KEY", "").strip()
        or (
            os.environ.get("MODEL_API_KEY", "").strip()
            if os.environ.get("MODEL_PROVIDER", "").strip().lower() == "nebius"
            else ""
        )
    )
    if not api_key:
        return {
            "status": "skipped",
            "reason": "NEBIUS_API_KEY not set yet (pending Nebius Builder Program approval)",
        }

    os.environ["MODEL_PROVIDER"] = "nebius"
    os.environ["NEBIUS_API_KEY"] = api_key
    model_id = os.environ.get("MODEL_API_MODEL", "").strip() or api_client.NEBIUS_DEFAULT_MODEL
    client = api_client.make_client("nebius")

    sample_img = (
        REPO_ROOT
        / "cases"
        / "meridian-invoice-audit"
        / "documents"
        / "pages"
        / "APEX-0003-p1.png"
    )
    content: list[dict] = [
        {
            "type": "input_text",
            "text": (
                "Inspect this synthetic delivery receipt image and return ONLY JSON: "
                '{"document_type": "...", "signature_visible": true|false, "summary": "one sentence"}'
            ),
        }
    ]
    if sample_img.is_file():
        b64 = base64.b64encode(sample_img.read_bytes()).decode("ascii")
        content.append(
            {"type": "input_image", "image_url": f"data:image/png;base64,{b64}"}
        )

    response = client.responses.create(
        model=model_id,
        input=[{"type": "message", "role": "user", "content": content}],
        text={"format": {"type": "json_object"}},
    )
    return {
        "status": "ok",
        "provider": "Nebius Token Factory",
        "base_url": str(client.base_url),
        "model": response.model or model_id,
        "multimodal_image_used": sample_img.name if sample_img.is_file() else None,
        "output_text": response.output_text[:400],
        "usage": response.usage.model_dump(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Verify Tavily + Nebius Token Factory (NVIDIA Nemotron 3.5 Super VL) stack."
    )
    parser.add_argument(
        "--query",
        default="Delaware 6 Del C 2301 legal rate of interest prejudgment contract dispute",
        help="Public legal/regulatory query for the Tavily Search + Extract smoke test.",
    )
    args = parser.parse_args()

    _load_dotenv(AGENT_DIR / ".env")
    report = {
        "tavily": check_tavily(args.query),
        "nebius_nemotron_vl": check_nebius_nemotron(),
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
