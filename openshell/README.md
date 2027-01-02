# NVIDIA OpenShell Defense-in-Depth Sandbox

VeriSight AI pairs **NVIDIA OpenShell** (OS/kernel & network enforcement) with VeriSight's semantic forensic gates (Layout-Aware Second Reader, Decimal damages engine, privilege redaction, Adversarial Audit, and HITL Tavily approval).

## Why Defense-in-Depth Matters
- **OS & Network Layer (OpenShell):** Mounts `/cases` read-only via Linux Landlock ABI 3, writes only to `/artifacts`, blocks all unapproved egress by default (`enforcement_mode: enforce`), and injects real `NEBIUS_API_KEY` / `TAVILY_API_KEY` credentials solely inside the external Supervisor proxy (the agent inside the sandbox only sees opaque placeholders).
- **Semantic Layer (VeriSight AI):** Independent assessments (including CSA) note that OS sandboxes cannot inspect semantic prompt injections or catch hallucinated figures sent to an allowed endpoint. VeriSight's Second Reader, privilege gate, and HITL workflow close that semantic gap.

## Validation & Fallback
```bash
# Lint the hardened policy offline
openshell policy lint openshell/policy.yaml
```
> **Platform Note:** NVIDIA OpenShell requires Linux Kernel 6.2+ with Landlock ABI 3 (experimental on Windows via WSL 2). On macOS or older kernels, VeriSight automatically falls back to its pure-Python execution path while preserving all semantic and cryptographic controls.
