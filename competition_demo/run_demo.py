"""Check proposed citations against the sample PDF and write an HTML report.

The candidates are hand-written stand-ins for model output; no AI is called.
Run: python -m competition_demo.run_demo [--hard]
"""
import html
import json
import sys
from pathlib import Path

from local_verify import verify_pdf_quotes
from local_verify.pdf import extract_pdf

SAMPLES = Path(__file__).parent / "samples"
FOUND = {"exact_match", "normalized_match"}

def run(pdf=SAMPLES / "case.pdf", candidates=SAMPLES / "candidates.json"):
    items = json.loads(Path(candidates).read_text(encoding="utf-8"))
    extraction = extract_pdf(pdf)
    # The batch API rejects the whole batch for one bad page number, so filter first.
    valid = [{k: c[k] for k in ("candidate_id", "page_number", "quote")}
             for c in items if c["page_number"] <= extraction["page_count"]]
    batch = verify_pdf_quotes(path=pdf, candidates=valid,
                              expected_sha256=extraction["source"]["sha256"])
    status = {r["candidate_id"]: r["status"] for r in batch["results"]}
    rows = [{**c, "status": status.get(c["candidate_id"], "page_out_of_range")} for c in items]
    return batch["source"]["sha256"], rows

def report(sha, rows):
    body = "".join(
        f'<tr class="{"ok" if r["status"] in FOUND else "no"}">'
        + "".join(f"<td>{html.escape(str(r[k]))}</td>" for k in ("claim", "page_number", "quote", "status"))
        + "</tr>" for r in rows)
    return f"""<!doctype html><meta charset="utf-8"><title>VeriSight citation check</title>
<style>body{{font:16px system-ui;margin:2rem;background:#fff;color:#111}}table{{border-collapse:collapse}}
td,th{{border:1px solid #999;padding:.5rem}}.ok{{background:#dff5e1}}.no{{background:#fde2e2}}</style>
<h1>Citation check (synthetic data)</h1>
<p>A match means the text occurs on that page. It does not show that the claim is true.</p>
<p>Source SHA-256: <code>{sha}</code></p>
<table><tr><th>Proposed claim</th><th>Page</th><th>Quote</th><th>Result</th></tr>{body}</table>"""

def main():
    hard = "--hard" in sys.argv
    sha, rows = run(SAMPLES / "hard_case.pdf", SAMPLES / "hard_candidates.json") if hard else run()
    Path("verisight_demo_report.html").write_text(report(sha, rows), encoding="utf-8")
    for r in rows:
        print(f'{r["candidate_id"]}  {r["status"]:18} {r["claim"]}')
    print(f'{sum(r["status"] == r["expected"] for r in rows)}/{len(rows)} match the expected results')
    print("Report: verisight_demo_report.html")

if __name__ == "__main__":
    main()
