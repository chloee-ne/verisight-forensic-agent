"""Flag found citations that still need a person: drafts, amendments, exceptions.

keyword_warnings is a crude baseline fitted to the sample case. model_warnings asks a
model, and keeps a warning only if the model's own evidence quote is found on its page.
"""
import json
import re

from local_verify import normalize_text

FOUND = {"exact_match", "normalized_match"}
KINDS = {"draft": "Draft or unsigned", "amended": "Changed elsewhere",
         "exception": "Has an exception", "disputed": "One side's account"}


def keyword_warnings(pages, row):
    """pages is a list of page texts; returns [{kind, page_number, quote}]."""
    own = pages[row["page_number"] - 1]
    draft = re.search(r"[^.\n]*\b(unsigned|not in force)\b[^.\n]*", own, re.I)
    if draft:
        return [{"kind": "draft", "page_number": row["page_number"], "quote": draft[0].strip()}]
    found = []
    # The section is the "Section N." line that holds the quote.
    section = next((s for s, text in re.findall(r"^(Section \d+)\. (.*)$", own, re.M)
                    if normalize_text(row["quote"]) in normalize_text(text)), None)
    for n, text in enumerate(pages, 1):
        if not section or n == row["page_number"] or re.search(r"\b(unsigned|not in force)\b", text, re.I):
            continue
        for kind, pattern in (("amended", rf"{section} is amended[^\n]*"),
                              ("exception", rf"[^\n]*{section} does not apply[^\n]*")):
            hit = re.search(pattern, text)
            if hit:
                found.append({"kind": kind, "page_number": n, "quote": hit[0].strip()})
    return found


def model_warnings(ask, pages, row):
    """Return checked warnings, or None if the model's reply could not be read."""
    from .ai_run import parse

    document = "\n\n".join(f"[PAGE {n}]\n{t or '(no text)'}" for n, t in enumerate(pages, 1))
    reply = parse(ask(
        f"Claim: {json.dumps(row['claim'])}. Cited page {row['page_number']}: "
        f"{json.dumps(row['quote'])}. Is there a reason a person should not rely on this "
        "citation alone? Return a list of {\"kind\": one of " + ", ".join(KINDS) +
        ", \"page_number\": int, \"quote\": verbatim evidence}, or [] if none.\n\n" + document))
    if reply is None:
        return None
    checked = []
    for item in reply:
        page, quote = item.get("page_number"), item.get("quote")
        if item.get("kind") not in KINDS or type(page) is not int or not 1 <= page <= len(pages):
            continue
        if not isinstance(quote, str) or not quote.strip() or len(quote) > 10_000:
            continue
        if normalize_text(quote) in normalize_text(pages[page - 1]):
            checked.append({"kind": item["kind"], "page_number": page, "quote": quote})
    return checked
