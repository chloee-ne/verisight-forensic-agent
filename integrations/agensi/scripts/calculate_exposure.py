#!/usr/bin/env python3
"""Illustrative arithmetic only; not a legal damages or liability determination."""

import argparse


def calculate(claimed_amount: float, contractual_cap: float) -> float:
    if claimed_amount < 0 or contractual_cap < 0:
        raise ValueError("Amounts must be non-negative.")
    return min(claimed_amount, contractual_cap)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Calculate the lower of a claimed amount and a supplied cap."
    )
    parser.add_argument("--claimed", type=float, required=True, help="Claimed amount")
    parser.add_argument("--cap", type=float, required=True, help="Supplied contractual cap")
    args = parser.parse_args()

    result = calculate(args.claimed, args.cap)
    print(f"Illustrative capped amount: {result:.2f}")
    print("Arithmetic only; does not determine legal recoverability or liability.")


if __name__ == "__main__":
    main()
