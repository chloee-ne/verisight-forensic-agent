"""The memo rules. Called when the agent calls submit_memo with VERIFICATION=on, and by
./helper verify RUN --memo.

    run_verification(ctx, memo) -> {"passed": bool, "feedback": [problem, ...]}
"""

from __future__ import annotations

from agent_kit.document_text import normalize


def _failure(message: str) -> dict:
    """Return a verification failure, never an approval."""
    return {"passed": False, "feedback": [message]}


def _validate_findings(memo: dict, checklist: dict) -> tuple | dict:
    """Validate memo structure before applying business rules."""
    raw_findings = memo.get("findings", [])

    if raw_findings is None:
        raw_findings = []

    if not isinstance(raw_findings, list):
        return _failure("memo findings must be a list")

    findings = {}
    problems = []

    for index, finding in enumerate(raw_findings):
        label = f"finding {index + 1}"

        if not isinstance(finding, dict):
            return _failure(f"{label} must be an object")

        item = finding.get("item")
        if not isinstance(item, str) or not item.strip():
            return _failure(
                f"{label} must contain a non-empty string 'item'"
            )

        if item not in checklist:
            return _failure(
                f"{label} references unknown checklist item '{item}'"
            )

        status = finding.get("status")
        if status not in ("proven", "not_proven", "escalated"):
            return _failure(
                f"{label} has an invalid status for checklist item '{item}'"
            )

        claim_type = finding.get("claim_type")
        if claim_type not in ("fact", "characterization", "inference", "hypothesis"):
            return _failure(
                f"{label} for {item} must classify claim_type as fact, characterization, inference, or hypothesis"
            )
        reasoning = finding.get("reasoning")
        if not isinstance(reasoning, str):
            return _failure(f"{label} for {item} must contain a string 'reasoning'")
        if claim_type in ("inference", "hypothesis") and not reasoning.strip():
            return _failure(
                f"{label} for {item} is an {claim_type} and must explain its reasoning"
            )
        if claim_type == "hypothesis" and status == "proven":
            return _failure(
                f"{label} for {item} is a hypothesis and cannot be marked proven"
            )

        counterevidence = finding.get("counterevidence")
        if not isinstance(counterevidence, list):
            return _failure(
                f"{label} for {item} must contain a list 'counterevidence' (use an empty list when none was found)"
            )
        if len(counterevidence) > 3:
            return _failure(f"{label} for {item} contains more than 3 counterevidence citations")
        assessment = finding.get("counterevidence_assessment")
        if not isinstance(assessment, str) or len(assessment.strip()) < 12:
            return _failure(
                f"{label} for {item} must explain how counterevidence was assessed"
            )
        for counter_index, citation in enumerate(counterevidence):
            counter_label = f"{label} counterevidence citation {counter_index + 1}"
            if not isinstance(citation, dict):
                return _failure(f"{counter_label} must be an object")
            if citation.get("effect") not in ("undermines", "qualifies", "not_material"):
                return _failure(
                    f"{counter_label} must classify its effect as undermines, qualifies, or not_material"
                )
            if not isinstance(citation.get("assessment"), str) or len(citation["assessment"].strip()) < 8:
                return _failure(f"{counter_label} must explain its effect")

            document_id = citation.get("document_id")
            page = citation.get("page")
            quote = citation.get("quote")
            if not isinstance(document_id, str) or not document_id.strip():
                return _failure(f"{counter_label} must contain a non-empty document_id")
            if isinstance(page, bool) or not isinstance(page, int) or page < 1:
                return _failure(f"{counter_label} must contain a positive integer page")
            if not isinstance(quote, str) or not quote.strip():
                return _failure(f"{counter_label} must contain a non-empty quote")

        summary = finding.get("summary")
        if not isinstance(summary, str) or not summary.strip():
            return _failure(
                f"{label} must contain a non-empty string 'summary'"
            )

        citations = finding.get("citations")
        if not isinstance(citations, list):
            return _failure(
                f"{label} must contain a list 'citations'"
            )

        if len(citations) > 3:
            return _failure(
                f"{label} contains more than 3 citations"
            )

        for citation_index, citation in enumerate(citations):
            citation_label = (
                f"{label} citation {citation_index + 1}"
            )

            if not isinstance(citation, dict):
                return _failure(
                    f"{citation_label} must be an object"
                )

            document_id = citation.get("document_id")
            if (
                not isinstance(document_id, str)
                or not document_id.strip()
            ):
                return _failure(
                    f"{citation_label} must contain a non-empty "
                    "'document_id'"
                )

            page = citation.get("page")
            if (
                isinstance(page, bool)
                or not isinstance(page, int)
                or page < 1
            ):
                return _failure(
                    f"{citation_label} must contain a positive integer 'page'"
                )

            quote = citation.get("quote")
            if not isinstance(quote, str) or not quote.strip():
                return _failure(
                    f"{citation_label} must contain a non-empty string "
                    "'quote'"
                )

        if item in findings:
            problems.append(
                f"duplicate finding for checklist item {item}"
            )
            continue

        findings[item] = finding

    return findings, problems


def run_verification(ctx, memo: dict) -> dict:
    if not isinstance(memo, dict):
        return _failure("memo must be an object")

    structure_problems = []
    conclusion = memo.get("conclusion")
    if not isinstance(conclusion, str) or not conclusion.strip():
        structure_problems.append(
            "memo must contain a non-empty string 'conclusion'"
        )

    raw_gaps = memo.get("gaps")
    gaps_is_string = isinstance(raw_gaps, str)
    gaps = raw_gaps if gaps_is_string else ""
    if not gaps_is_string:
        structure_problems.append("memo must contain a string 'gaps' section")

    case = ctx.case
    checklist = case.data["checklist"]

    if not checklist:
        return {
            "passed": False,
            "feedback": structure_problems + [
                "there is no checklist yet: call set_checklist first"
            ],
        }

    validation = _validate_findings(memo, checklist)

    if isinstance(validation, dict):
        return {
            "passed": False,
            "feedback": structure_problems + list(validation.get("feedback") or []),
        }

    findings, problems = validation
    problems = structure_problems + problems

    unresolved_items = [
        item
        for item, finding in findings.items()
        if finding.get("status") in ("not_proven", "escalated")
    ]
    if unresolved_items and gaps_is_string and not gaps.strip():
        problems.append(
            "memo gaps must explain the unresolved findings for: "
            + ", ".join(sorted(unresolved_items))
        )

    problems += _quality_review_problems(case, memo, checklist, findings)

    for item, entry in checklist.items():
        finding = findings.get(item)

        if finding is None:
            problems.append(f"no finding for {item}")
            continue

        problems += _item_problems(
            case,
            item,
            entry,
            finding,
        )

    if case.open_requests():
        problems.append("an evidence request is still open")

    return {
        "passed": not problems,
        "feedback": problems,
    }


def _item_problems(case, item: str, entry: dict, finding: dict) -> list:
    problems = []

    checklist_status = entry.get("status")
    finding_status = finding.get("status")
    proven = finding_status == "proven"
    citations = finding["citations"]

    if checklist_status == "open":
        problems.append(
            f"{item} is neither proven nor escalated: "
            "record a fact or call request_evidence"
        )
    elif checklist_status in ("proven", "escalated"):
        # The checklist records evidence collection; the memo records
        # the conclusion. Recorded facts can exist without proving a claim.
        if finding_status not in (checklist_status, "not_proven"):
            problems.append(
                f"{item} is {checklist_status} in the checklist "
                f"but {finding_status} in the memo"
            )
    else:
        problems.append(
            f"{item} has an invalid checklist status: {checklist_status}"
        )

    if proven and not citations:
        problems.append(
            f"{item} is marked proven but cites nothing"
        )

    if proven and entry.get("needs_signature_check"):
        problems += _signature_problems(
            case,
            item,
            citations,
            finding.get("signer"),
        )

    for citation in citations:
        problems += _citation_problems(
            case,
            item,
            citation,
        )

    for citation in finding["counterevidence"]:
        problems += _citation_problems(
            case,
            item,
            citation,
            allow_global_counterevidence=True,
        )
        if any(
            source["document_id"] == citation["document_id"]
            and source["page"] == citation["page"]
            and normalize(source["quote"]) == normalize(citation["quote"])
            for source in citations
        ):
            problems.append(
                f"{item} lists the same source quotation as both supporting evidence and counterevidence"
            )

    return problems


def _normalise_signer(value: object) -> str:
    """Normalise an attributed signer name for a conservative record-to-memo match."""
    if not isinstance(value, str):
        return ""
    return " ".join(value.split()).casefold()


def _signature_problems(
    case, item: str, citations: list, signer: object
) -> list:
    expected_signer = _normalise_signer(signer)
    if not expected_signer:
        return [
            f"{item} depends on a signature but the memo finding does not "
            "identify the attributed signer"
        ]

    cited_pages = {
        (citation["document_id"], citation["page"])
        for citation in citations
    }

    checks = [
        check
        for check in case.data.get("signature_checks", [])
        if (check.get("document_id"), check.get("page")) in cited_pages
        and _normalise_signer(check.get("signer")) == expected_signer
    ]

    if not checks:
        return [
            f"{item} rests on a signature attributed to {str(signer).strip()}, but "
            "no cited document was checked with check_signatures for that signer "
            "on the cited page"
        ]

    problems = []
    for check in checks:
        reference = check.get("reference") or {}
        reference_document_id = reference.get("document_id")
        reference_review = check.get("reference_review") or {}

        if reference_document_id and case.flagged(reference_document_id):
            problems.append(
                f"{item} uses a signature reference from confidential document "
                f"{reference_document_id}; choose a non-confidential specimen"
            )
        elif reference_review.get("decision") != "confirmed":
            decision = reference_review.get("decision", "not recorded")
            problems.append(
                f"{item} cannot be proven from visual signature screening alone: "
                f"reference provenance and signer attribution for "
                f"{reference_document_id or 'the reference page'} are {decision}; "
                "a human reviewer must confirm them first"
            )

        if check.get("verdict") != "consistent":
            problems.append(
                f"{item} is marked proven, but the signature attributed to "
                f"{check.get('signer')} on {check['document_id']} "
                f"p{check.get('page')} is {check.get('verdict')}: mark the item "
                "not proven and name it as a gap"
            )
    return problems


def _quality_review_problems(case, memo: dict, checklist: dict, findings: dict) -> list:
    """Validate explicit cross-finding conflict and limitation review."""
    problems = []
    quality = memo.get("quality_review")
    if not isinstance(quality, dict):
        return ["memo must include a structured 'quality_review' object"]

    cross_review = quality.get("cross_finding_review")
    if not isinstance(cross_review, str) or len(cross_review.strip()) < 20:
        problems.append(
            "quality_review.cross_finding_review must explain how the findings were checked for cross-document and cross-finding conflicts"
        )

    limitations = quality.get("limitations")
    if not isinstance(limitations, list) or not limitations:
        problems.append(
            "quality_review.limitations must be a non-empty list; state material limits or explicitly say none were identified"
        )
        limitations = []
    elif any(not isinstance(value, str) or not value.strip() for value in limitations):
        problems.append("quality_review.limitations entries must be non-empty strings")

    limitation_text = " ".join(
        value for value in limitations if isinstance(value, str)
    ).casefold()
    for item, finding in findings.items():
        if finding.get("status") in ("not_proven", "escalated") and item.casefold() not in limitation_text:
            problems.append(
                f"quality_review.limitations must explicitly name unresolved checklist item {item}"
            )

    raw_contradictions = quality.get("contradictions")
    if not isinstance(raw_contradictions, list):
        problems.append("quality_review.contradictions must be a list (empty when none were identified)")
        raw_contradictions = []

    referenced_counterevidence: set[tuple[str, int, str]] = set()
    for finding in findings.values():
        for citation in finding.get("counterevidence", []):
            referenced_counterevidence.add(
                (citation["document_id"], citation["page"], normalize(citation["quote"]))
            )

    for index, conflict in enumerate(raw_contradictions):
        label = f"quality_review contradiction {index + 1}"
        if not isinstance(conflict, dict):
            problems.append(f"{label} must be an object")
            continue

        items = conflict.get("items")
        if (
            not isinstance(items, list)
            or not items
            or len(items) > 2
            or any(not isinstance(item, str) or item not in checklist for item in items)
            or len(set(items)) != len(items)
        ):
            problems.append(f"{label} must identify one or two known checklist item IDs")
            continue

        description = conflict.get("description")
        if not isinstance(description, str) or len(description.strip()) < 12:
            problems.append(f"{label} must describe the conflicting statements")
        disposition = conflict.get("disposition")
        if disposition not in ("resolved", "unresolved"):
            problems.append(f"{label} disposition must be resolved or unresolved")
        resolution = conflict.get("resolution")
        if not isinstance(resolution, str) or len(resolution.strip()) < 8:
            problems.append(f"{label} must explain the resolution or why it remains unresolved")

        citations = conflict.get("citations")
        if not isinstance(citations, list) or len(citations) < 2 or len(citations) > 4:
            problems.append(f"{label} must cite 2–4 exact source passages")
            continue
        source_keys = set()
        for citation_index, citation in enumerate(citations):
            citation_label = f"{label} citation {citation_index + 1}"
            if not isinstance(citation, dict):
                problems.append(f"{citation_label} must be an object")
                continue
            document_id, page, quote = (
                citation.get("document_id"),
                citation.get("page"),
                citation.get("quote"),
            )
            if (
                not isinstance(document_id, str)
                or not document_id.strip()
                or isinstance(page, bool)
                or not isinstance(page, int)
                or page < 1
                or not isinstance(quote, str)
                or not quote.strip()
            ):
                problems.append(f"{citation_label} needs document_id, positive integer page, and exact quote")
                continue
            if case.flagged(document_id):
                problems.append(f"{citation_label} cites confidential document {document_id}")
                continue
            key = (document_id, page, normalize(quote))
            source_keys.add(key)
            if not any(
                fact.get("document_id") == document_id
                and fact.get("page") == page
                and normalize(fact.get("quote", "")) == normalize(quote)
                and fact.get("item") in set(items) | {"counterevidence"}
                for fact in case.data["facts"]
            ):
                problems.append(
                    f"{citation_label} has no matching recorded fact for the identified item(s)"
                )
        if len(source_keys) < 2:
            problems.append(f"{label} must cite at least two distinct source passages")

        if disposition == "unresolved":
            if not all(item.casefold() in limitation_text for item in items):
                problems.append(
                    f"{label} is unresolved and every affected item must be named in quality_review.limitations"
                )

        for citation in citations:
            if isinstance(citation, dict):
                document_id, page, quote = (
                    citation.get("document_id"), citation.get("page"), citation.get("quote")
                )
                if isinstance(document_id, str) and isinstance(page, int) and not isinstance(page, bool) and isinstance(quote, str):
                    referenced_counterevidence.add(
                        (document_id, page, normalize(quote))
                    )

    # The dedicated checklist item is an inventory of adverse evidence. Do not let
    # its recorded facts disappear from the final memo's counterevidence treatment.
    for fact in case.data.get("facts", []):
        if fact.get("item") != "counterevidence":
            continue
        key = (
            fact.get("document_id"),
            fact.get("page"),
            normalize(fact.get("quote", "")),
        )
        if key not in referenced_counterevidence:
            problems.append(
                "recorded counterevidence fact "
                f"{fact.get('document_id')} p{fact.get('page')} must be addressed in a finding's counterevidence or the contradiction register"
            )
    return problems


def _citation_problems(
    case, item: str, citation: dict, *, allow_global_counterevidence: bool = False
) -> list:
    document_id = citation["document_id"]
    page = citation["page"]

    if case.flagged(document_id):
        return [
            f"{document_id} is confidential and can never be cited"
        ]

    quote = normalize(citation["quote"])

    allowed_items = {item}
    if allow_global_counterevidence:
        allowed_items.add("counterevidence")
    if any(
        fact["item"] in allowed_items
        and fact["document_id"] == document_id
        and fact["page"] == page
        and normalize(fact["quote"]) == quote
        for fact in case.data["facts"]
    ):
        return []

    return [
        f"citation has no matching recorded fact for checklist item "
        f"{item}: {document_id} p{page}"
    ]
