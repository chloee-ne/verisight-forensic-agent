# VeriSight AI — 90-Second Hackathon & Portfolio Demo Script

**Target Audience:** Hackathon judges, hiring managers (Finance, Business Analytics, Consulting, AI Research).  
**Setup Before Recording:** Open `https://chloee-ne.github.io/verisight-forensic-agent/` (or local `http://127.0.0.1:8765/preview`) in 16:9 widescreen, plus `docs/VeriSight_Forensic_Report.html` in a second tab.

---

## 0:00 – 0:15 · The Hook (Problem & Stakes)
**On screen:** Show the VeriSight Workspace split-screen (Document Viewer on left, Checklist & Facts on right).  
**Voiceover:**  
> "In commercial disputes and forensic accounting, reviewing thousands of pages costs firms tens of thousands of dollars—and a standard LLM that hallucinates a single quote or leaks a privileged email is a legal liability. That's why I built **VeriSight AI**: a verifiable multimodal investigation agent."

## 0:15 – 0:40 · Live Agent Trace & Honest Abstention (HITL)
**On screen:** Click the **Live Agent Trace** tab → click **▶ Next Step** 3–4 times to step through turns → click **High Contrast** filter on the Document Viewer.  
**Voiceover:**  
> "Instead of summarizing blindly, VeriSight runs an auditable ReAct loop. Every fact is SHA-256 hash-linked to an exact document page. When our verification gate detects missing evidence or a faint scan—like here on *Northbridge v. Caldera*—VeriSight refuses to guess. It halts safely at 67% coverage and escalates structured requests for human counsel."

## 0:40 – 1:05 · Financial Exposure & Two-Stage HITL Dossier
**On screen:** Click **View Sample Dossier (HTML)** to show Stage 1 (67% Pause) vs. Stage 2 (83% Resolved) → scroll to the **Financial Exposure & Sensitivity Model** table → click **Download Sample CSV**.  
**Voiceover:**  
> "Once counsel resolves the gap, VeriSight clears the memo and runs `quantify_damages` using exact `Decimal` arithmetic—separating the \$4.19 million contractual cap from the \$9.13 million uncapped claim, modeling Downside, Base Midpoint, and Upside scenarios with simple pre-judgment interest, and exporting an audit-ready reconciliation CSV."

## 1:05 – 1:30 · Multimodal Generalization, Benchmark & Close
**On screen:** Switch to GitHub `README.md` showing the Baseline vs. VeriSight benchmark table (25% → 100% citation precision, 0 privilege leaks), the SAM 3.1 signature comparison, and Case #2 (*Meridian Logistics v. Apex Freight*).  
**Voiceover:**  
> "Our offline verification benchmark cuts ungrounded citations and privilege leaks to zero in under a millisecond, works across Meta, Gemini, OpenAI, and local Ollama, and generalizes across multiple disputes—from ERP failures to commercial invoice audits—backed by 350+ automated tests. VeriSight AI: auditable AI that knows when to stop and ask a human."
