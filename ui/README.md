# Agent Console (`ui/`)

Local browser console for VeriSight AI (`http://127.0.0.1:8765`). Shows the live investigation workflow: start runs, watch the plan-act-observe timeline, inspect the checklist and evidence records, review signature-screening results, and act as the human reviewer (release evidence, answer a request, approve or reject the memo).

The console is a companion interface; it does not authenticate evidence or replace professional review.

## Run

From the repository root:

```bash
python3 ui/ui.py
# open http://127.0.0.1:8765
```

It detects the repository root automatically (the folder containing `ui/`). Also serves the Interactive Workspace Preview at `/preview` and the two-stage sample dossier at `/dossier`. `--port` changes the port. Python standard library only. Binds to 127.0.0.1.

## Making a run easy to follow

- **Tools Available** (left): the tools the model can call this session, with their parameters.
- **Case** (header): pick any folder under `cases/` that has an `objective.md`. Switching sets `CASE_DIR` in `agent/.env` and resets the inbox to that case's documents (runs are kept); it is disabled while the agent runs.
- **The agent's assignment** (centre): the selected case's `objective.md` (its path is shown in the header), rendered as Markdown. Click the header to collapse it.
- **Checklist** (right): the checklist the agent drafted, item by item: the question, what evidence settles it, its status (open / proven / escalated), each fact as it is recorded (document · page · quote), and the signature-screening verdict on items that need one. With a ground-truth checklist, the header shows the coverage score and feedback; the agent itself never sees the score.
- **Show the source line**: click a recorded quote to open the original page with the line marked (needs Poppler; scans also need Tesseract). No box is drawn when the quote's figures cannot be found, so check the page yourself.
- **Timeline**: one card per turn with three rows. **Plan**: the agent's model call (tokens). **Act**: the one tool it chose and its arguments; details list documents read and pages screened. **Observe**: the returned outcome, including checklist feedback, facts recorded, memo checks, escalations, and signature-screening results.
- **Step through turns**: tick it before Start; the run pauses before every turn until you click **Next turn** (or **Run to end**).
- **Run** (below the timeline): pick a run, its status, counts, and the agent's terminal output.

## What it uses from the workshop

- Reads saved run progress, case records, page images, `agent/.env` (only CASE_DIR, verification setting, and whether a key is set; the key itself is not sent to the browser), and the selected case objective and page images.
- **Verify this run**: runs memo/checklist checks on completed work; **Continue from the checklist, verification on** creates a new run from the checklist step.
- Runs agent commands such as `./helper run`, `./helper review`, `./helper verify`, and `world/release.py`.
- Writes the step-mode control file and the `CASE_DIR` line of `agent/.env` when switching cases; other environment settings are left untouched.
- The console binds to localhost (`127.0.0.1`).

## Signature screening: important distinction

The current `check_signatures` implementation uses SAM 3.1 for visual region screening and Muse Spark for a visual consistency assessment. It is not a placeholder that automatically returns `consistent`.

A `consistent` verdict means only that the supplied images were assessed as visually similar. It does not authenticate a signature, identify the signer, prove the reference sample's provenance, or establish signing authority. Other outcomes such as `inconsistent`, `unclear`, or `unsigned` are recorded for human review. All results require independent review; they are not certified forensic conclusions.

## Typical review flow

1. Inspect the checklist and source-linked evidence.
2. Review any missing-evidence request and release new material only when authorized.
3. Inspect the signature-screening pages and limitations where relevant.
4. Review the memo checks and supporting quotations.
5. Make the final approve/reject decision as a human reviewer.
