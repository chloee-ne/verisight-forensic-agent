# VeriSight Case Evidence Review — Agensi Skill

This is the canonical marketplace-oriented Skill source package maintained
inside the VeriSight repository. It is separate from the full Python application.

## Distributable contents

The ZIP builder packages exactly these files, with `SKILL.md` at the archive root:

- `SKILL.md` — operating instructions and workflow.
- `references/investigation-methodology.md` — investigation process and chronology.
- `references/evidence-rules.md` — source handling, citation, privilege, and evidence limits.
- `references/verification-rules.md` — citation, claim-support, and memo quality checks.
- `templates/evidence-ledger.md` — evidence register.
- `templates/investigation-checklist.md` — issue checklist and plan.
- `templates/forensic-memo.md` — draft investigation memo.
- `scripts/calculate_exposure.py` — dependency-free arithmetic helper.

This repository-only `README.md` is not included in the marketplace ZIP.

## Build and test

From the repository root:

```bash
python scripts/build_verisight_skill_zip.py
python -m unittest tests.test_agensi_skill -v
```

The default ZIP output is `dist/verisight-skill.zip`. The builder validates the
manifest, `name` and `description` metadata, script size, archive contents,
and ZIP integrity.

## Product boundary

The Skill guides an AI agent through document inventory, factual checklists,
evidence ledgers, chronology, contradictions, missing-evidence requests,
financial arithmetic, and draft memo preparation. It does not include the
agent loop, persistent case-management system, document transcription
pipeline, Meta API client, web interface, or application verification engine.

The buyer's agent must have authorized access to the case documents and
suitable document-reading and MCP/tool capabilities. The Skill does not claim
that Meta Muse Spark 1.3 or SAM 3.1 are available through any marketplace
provider unless availability is independently confirmed.

## Safety and validation

This Skill is not legal advice, a forensic opinion, an audit opinion, or an
authentication service. It does not determine liability, fraud, signer
identity, signature authenticity, causation, or legal recoverability. Outputs
require review by an appropriately qualified human.

Do not submit privileged, confidential, personal, regulated, or commercially
sensitive material to an external provider without authorization and suitable
contractual, privacy, and security safeguards.

Status: experimental / pre-release. Package tests verify structure and
arithmetic only; they do not establish independent forensic accuracy or
validate live agent performance.
