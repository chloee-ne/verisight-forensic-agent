#!/usr/bin/env python3
"""Calculate arithmetic differences between a stated cap and a claimed total.

This standalone helper uses only the Python standard library. It does not
validate source documents, contract interpretation, payments, damages,
causation, recoverability, or legal entitlement. The caller must establish and
label both inputs from authorized, non-privileged source records before use.

Example:
    python calculate_exposure.py --cap 4187500.00 --claim 9127500.00 --currency USD
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
from typing import Sequence

CENT = Decimal("0.01")
MAX_AMOUNT = Decimal("999999999999999999.99")
DECIMAL_INPUT = re.compile(r"^-?\d+(?:\.\d{1,2})?$")


def parse_amount(raw: str, label: str) -> Decimal:
    """Parse a non-negative decimal currency amount with at most two decimals."""
    if not isinstance(raw, str) or not DECIMAL_INPUT.fullmatch(raw.strip()):
        raise argparse.ArgumentTypeError(
            f"{label} must be a plain decimal with at most two decimal places"
        )
    try:
        amount = Decimal(raw.strip())
    except (InvalidOperation, TypeError):
        raise argparse.ArgumentTypeError(f"{label} must be a valid decimal amount")
    if not amount.is_finite():
        raise argparse.ArgumentTypeError(f"{label} must be finite")
    if amount < 0:
        raise argparse.ArgumentTypeError(f"{label} cannot be negative")
    if amount > MAX_AMOUNT:
        raise argparse.ArgumentTypeError(f"{label} exceeds the supported amount range")
    return amount.quantize(CENT)


def money(value: Decimal) -> str:
    """Format a decimal amount to two places using half-up rounding."""
    return str(value.quantize(CENT, rounding=ROUND_HALF_UP))


def calculate(cap: Decimal, claim: Decimal, currency: str) -> dict:
    """Return source-labelled arithmetic; make no evidentiary or legal conclusion."""
    difference = claim - cap
    above_cap = max(difference, Decimal("0"))

    with localcontext() as context:
        context.prec = 40
        multiple = (claim / cap) if cap > 0 else None
        cap_coverage = (cap / claim * Decimal("100")) if claim > 0 else None

        return {
            "calculation": "claimed_amount_minus_stated_cap_arithmetic_only",
            "status": "arithmetic_only_not_independently_verified",
            "currency": currency.upper(),
            "inputs": {
                "stated_cap": money(cap),
                "claimed_total": money(claim),
            },
            "outputs": {
                "claim_minus_cap_arithmetic": money(difference),
                "amount_above_cap_arithmetic": money(above_cap),
                "claim_to_cap_multiple": (
                    str(multiple.quantize(CENT, rounding=ROUND_HALF_UP))
                    if multiple is not None
                    else None
                ),
                "cap_as_percent_of_claim": (
                    str(cap_coverage.quantize(CENT, rounding=ROUND_HALF_UP))
                    if cap_coverage is not None
                    else None
                ),
            },
            "interpretation_limits": [
                "Arithmetic only; the inputs have not been independently verified.",
            "This is not a determination of legal exposure or recoverable damages.",
                "The stated cap may not be the contractually applicable cap.",
                "The calculation does not establish amounts invoiced, accepted, due, or actually paid.",
                "The calculation does not establish that a claimed loss was incurred, accounted for, caused, recoverable, or legally owed.",
                "The calculation does not interpret exclusions, exceptions, waivers, or the legal applicability of a cap.",
                "Confirm that both inputs use the same currency, contract/SOW scope, date, and accounting basis.",
            ],
        }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Calculate the arithmetic difference between a stated cap and a claimed total. "
            "This is not a determination of legal exposure."
        )
    )
    parser.add_argument(
        "--cap",
        required=True,
        help="Stated cap amount, as a non-negative decimal (for example 4187500.00).",
    )
    parser.add_argument(
        "--claim",
        required=True,
        help="Claimed total amount, as a non-negative decimal (for example 9127500.00).",
    )
    parser.add_argument(
        "--currency",
        default="USD",
        help="Three-letter currency label (default: USD); no conversion is performed.",
    )
    parser.add_argument(
        "--indent",
        type=int,
        default=2,
        choices=range(0, 9),
        help="JSON indentation from 0 to 8 spaces (default: 2).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        cap = parse_amount(args.cap, "--cap")
        claim = parse_amount(args.claim, "--claim")
    except argparse.ArgumentTypeError as exc:
        parser.error(str(exc))

    currency = args.currency.strip()
    if len(currency) != 3 or not currency.isalpha():
        parser.error("--currency must be a three-letter currency code, such as USD or EUR")

    result = calculate(cap, claim, currency)
    print(json.dumps(result, indent=args.indent, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
