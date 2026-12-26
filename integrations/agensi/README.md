# VeriSight Case Evidence Review — Agensi Skill

This directory contains a marketplace-oriented Skill adaptation of VeriSight. It is intentionally separate from the original Python application.

## Contents

- `SKILL.md` — agent instructions and workflow.
- `references/evidence-methodology.md` — evidence handling and citation rules.
- `templates/evidence-ledger.md` — structured evidence register.
- `templates/investigation-checklist.md` — investigation planning template.
- `templates/investigation-memo.md` — human-reviewable memo template.
- `scripts/calculate_exposure.py` — dependency-free arithmetic helper for a simple contractual exposure scenario.

## Important scope note

This Skill is an AI-assisted document review workflow. It does not provide legal advice, determine liability, authenticate signatures, establish fraud, or replace a lawyer, forensic accountant, or qualified investigator. Outputs require human review.

The marketplace adaptation does not currently reproduce every capability of the original VeriSight application. In particular, model-specific multimodal processing and signature-screening workflows require separately configured and validated integrations.

## Use

Upload the Skill package to a compatible agent environment and follow that platform's current packaging and execution requirements. Provide only documents you are authorized to share. Do not submit privileged, confidential, personal, or regulated information to third-party services unless you have verified authorization, contractual safeguards, and data-handling terms.

## Status

Version: 0.1.0  
Status: Experimental / pre-release  
Validation: file structure and documentation review only; not yet independently validated across all supported agent clients or on real-world case files.
