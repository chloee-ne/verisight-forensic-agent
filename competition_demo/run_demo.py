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

from .warn import FOUND, KINDS, keyword_warnings

SAMPLES = Path(__file__).parent / "samples"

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
    pages = [p["text"] or "" for p in extraction["pages"]]
    for row in rows:
        if row["status"] in FOUND:
            row["warnings"] = keyword_warnings(pages, row)
    return batch["source"]["sha256"], rows

LABELS = {
    "exact_match": ("found", "Text match"),
    "normalized_match": ("found", "Text match (normalized)"),
    "not_found": ("missing", "Not found on page"),
    "page_out_of_range": ("missing", "Page does not exist"),
    "no_evidence": ("unchecked", "Model found no evidence"),
    "page_not_readable": ("unchecked", "Page has no readable text"),
    "invalid_candidate": ("unchecked", "Citation was malformed"),
}

STYLE = """
:root{--ink:#14213d;--muted:#56607a;--paper:#fff;--line:#d9dde6;--found:#17663a;--missing:#a4232b;--unchecked:#6b5a12}
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.5 "Segoe UI",system-ui,sans-serif}
main{max-width:62rem;margin:0 auto;padding:3rem 1.25rem}
h1{font-size:2rem;margin:0}
.note{color:var(--muted);max-width:40rem}
.totals{display:flex;flex-wrap:wrap;gap:.5rem 2rem;padding:1rem 0;border-block:2px solid var(--ink);margin:2rem 0 0}
.totals b{font-size:1.75rem;margin-right:.4rem}
ol{list-style:none;margin:0;padding:0}
li{display:grid;grid-template-columns:1fr 13rem;gap:1.5rem;padding:1.25rem 0;border-bottom:1px solid var(--line)}
h2{font-size:1.05rem;margin:0 0 .5rem}
blockquote{margin:0;font-family:Cambria,Georgia,serif;font-size:1.05rem}
.warn{margin:.6rem 0 0;padding:.5rem .75rem;background:#fff3cd;border-left:4px solid #b7791f}
.page{color:var(--muted);font-size:.875rem}
.verdict{border-left:6px solid;padding-left:.75rem;font-weight:600}
.found{color:var(--found)}.missing{color:var(--missing)}.unchecked{color:var(--unchecked)}
footer{color:var(--muted);font-size:.8rem;margin-top:2rem;overflow-wrap:anywhere}
@media (max-width:40rem){li{grid-template-columns:1fr;gap:.75rem}}
"""

def report(sha, rows, source="hand-written test citations", method="simple keyword rules"):
    esc = lambda value: html.escape(str(value))
    totals = {"found": 0, "missing": 0, "unchecked": 0}
    items = ""
    for r in rows:
        kind, label = LABELS.get(r["status"], ("unchecked", r["status"]))
        totals[kind] += 1
        retried = '<br><span class="page">After one retry</span>' if r.get("attempt") == 2 else ""
        if r.get("warnings") is None and "warnings" in r:
            notes = '<p class="warn">Review check failed. Read this one yourself.</p>'
        else:
            notes = "".join(f'<p class="warn"><b>{esc(KINDS[w["kind"]])}</b> (page {esc(w["page_number"])}): '
                            f'{esc(w["quote"])}</p>' for w in r.get("warnings", []))
        items += (f'<li><div><h2>{esc(r["claim"])}</h2><blockquote>\u201c{esc(r["quote"])}\u201d</blockquote>'
                  f'<span class="page">Cited page {esc(r["page_number"])}</span>{notes}</div>'
                  f'<div class="verdict {kind}">{esc(label)}{retried}</div></li>')
    names = {"found": "text matched", "missing": "not found", "unchecked": "not verified"}
    summary = "".join(f'<span class="{k}"><b>{n}</b>{names[k]}</span>' for k, n in totals.items())
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>VeriSight citation check</title><style>{STYLE}</style></head><body><main>
<h1>VeriSight citation check</h1>
<p class="note">Yellow notes mark reasons to look again, found by {esc(method)}. No note does not mean safe.</p>
<p class="note">Each quote is checked against the text of the page it cites. A text match confirms
only that the words occur in the extracted page text; it does not prove that the claim is supported,
the clause is in force, or the source is authentic. A person must review the surrounding evidence.</p>
<div class="totals">{summary}</div>
<ol>{items}</ol>
<footer>Synthetic data. Citations: {esc(source)}.<br>Source file SHA-256: {esc(sha)}</footer>
</main></body></html>"""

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
