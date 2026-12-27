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

## Buyer runtime, tools, and data flow

The Skill is loaded and run in the buyer's connected agent. It uses documents that the buyer supplies to that agent or exposes through a file connection the buyer has authorized.

- The package contains no built-in Agensi tool configuration and does not require an Agensi tool. The intended listing should select no Agensi tools.
- The only bundled script is a standalone arithmetic helper. It makes no network calls and reads only the command-line values passed to it.
- The buyer's own agent/model provider processes the Skill content, prompts, and document content under that provider's terms and privacy/retention settings. Tool-free use is not necessarily local-only.
- If the buyer separately connects an external tool, the agent may send the necessary prompt, file, link, or extracted content to that tool and its underlying model/data provider. The buyer must review that processing path before use.
- Agensi's published privacy materials describe the platform's Skill-load/usage records and separate handling of Agensi tool requests/results. Do not describe this package as a private workspace or promise that providers do not retain data.

Agensi's seller support identifies Claude, ChatGPT, Claude Code, Cursor, and Codex as buyer agent clients. The Skill is designed for loading through the Agensi connector in those environments, but this repository has not independently verified file reading, page mapping, reference retrieval, and script execution in every client. State this as intended compatibility, not universal testing.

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
contractual, privacy, and security safeguards. Tool-free use is not local-only:
the buyer's connected model provider may process prompts and document content.

Status: experimental / pre-release. Package tests verify structure and
arithmetic only; they do not establish independent forensic accuracy or
validate live agent performance.
