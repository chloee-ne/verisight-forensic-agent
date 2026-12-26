#!/usr/bin/env python3
"""Build and validate the Agensi Skill ZIP from the repository source tree."""

from __future__ import annotations

import argparse
import os
import re
import tempfile
import zipfile
from pathlib import Path

SKILL_RELATIVE = Path("integrations") / "agensi"
EXPECTED_FILES = (
    "SKILL.md",
    "references/investigation-methodology.md",
    "references/evidence-rules.md",
    "references/verification-rules.md",
    "templates/evidence-ledger.md",
    "templates/investigation-checklist.md",
    "templates/forensic-memo.md",
    "scripts/calculate_exposure.py",
)
MAX_SCRIPT_BYTES = 20 * 1024


def validate_source(skill_dir: Path) -> list[Path]:
    expected = set(EXPECTED_FILES)
    actual = {
        path.relative_to(skill_dir).as_posix()
        for path in skill_dir.rglob("*")
        if path.is_file()
    }
    missing = sorted(expected - actual)
    unexpected = sorted(actual - expected - {"README.md"})
    if missing or unexpected:
        details = []
        if missing:
            details.append("missing: " + ", ".join(missing))
        if unexpected:
            details.append("unexpected: " + ", ".join(unexpected))
        raise ValueError("Skill source tree is not package-clean (" + "; ".join(details) + ")")

    skill_text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    if not skill_text.startswith("---\n"):
        raise ValueError("SKILL.md must start with YAML frontmatter")
    frontmatter = skill_text.split("---\n", 2)[1]
    for field in ("name:", "description:"):
        if not re.search(rf"(?m)^{re.escape(field)}\s*\S", frontmatter):
            raise ValueError(f"SKILL.md frontmatter is missing a non-empty {field[:-1]}")

    script = skill_dir / "scripts" / "calculate_exposure.py"
    if script.stat().st_size >= MAX_SCRIPT_BYTES:
        raise ValueError(f"calculate_exposure.py must be smaller than {MAX_SCRIPT_BYTES} bytes")

    return [skill_dir / name for name in EXPECTED_FILES]


def build_skill_zip(repo_root: Path, output: Path) -> Path:
    """Validate source files and write a ZIP with SKILL.md at archive root."""
    repo_root = repo_root.resolve()
    skill_dir = repo_root / SKILL_RELATIVE
    output = output.expanduser().resolve()
    files = validate_source(skill_dir)

    if output == skill_dir or skill_dir in output.parents:
        raise ValueError("ZIP output must be outside the Skill source directory")

    output.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=".verisight-skill-", suffix=".zip", dir=output.parent)
    os.close(fd)
    temp_path = Path(temp_name)
    try:
        with zipfile.ZipFile(temp_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for path in files:
                archive.write(path, arcname=path.relative_to(skill_dir).as_posix())
        with zipfile.ZipFile(temp_path, "r") as archive:
            bad_member = archive.testzip()
            if bad_member:
                raise ValueError(f"ZIP integrity test failed at {bad_member}")
            if set(archive.namelist()) != set(EXPECTED_FILES):
                raise ValueError("ZIP members do not match the approved package manifest")
        os.replace(temp_path, output)
    finally:
        if temp_path.exists():
            temp_path.unlink()
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the VeriSight Agensi Skill ZIP")
    default_root = Path(__file__).resolve().parents[1]
    parser.add_argument("--repo-root", type=Path, default=default_root)
    parser.add_argument("--output", type=Path, default=default_root / "dist" / "verisight-skill.zip")
    args = parser.parse_args()
    result = build_skill_zip(args.repo_root, args.output)
    print(f"Built {result}")
    print(f"Included {len(EXPECTED_FILES)} files; SKILL.md is at ZIP root.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
