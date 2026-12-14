# Tanral Research Artifact (`v1.1.10`)

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24735363.svg)](https://doi.org/10.5281/zenodo.24735363)

**Manuscript**: *Tanral: A Cloud Control Plane for Coordinating Coding Agents Across Harnesses*  
- Author: **Zidan Zhu** ([ORCID: `0009-0000-6891-574X`](https://orcid.org/0009-0000-6891-574X) · `zidan.zhu@uairi.org`)  
- Affiliation: **Universal Artificial Intelligence Research Institute, Inc.** (`Ringgold ID: 862690` · `ISNI: 0000 0005 3244 5976`)  
- ACM TAAS Final Review Manuscript PDF (41 pages, 810 runs, 14 TLC logs, 269-snapshot log audit): [`manuscripts/tanral-taas-review-v2.14.pdf`](manuscripts/tanral-taas-review-v2.14.pdf)  
- English Preprint PDF (v2.5, 32 pages): [`manuscripts/tanral-preprint-en-v2.5.pdf`](manuscripts/tanral-preprint-en-v2.5.pdf)  
- Publication-Grade Vector Figures (10 × PDF-1.4 + SVG + build scripts): [`figures/`](figures/)  
- Complete Redaction Manifest (64 files across 8 cohorts): [`REDACTIONS.md`](REDACTIONS.md)  
- Verbatim CLI Hint-Rendering Excerpt (134 lines): [`contracts/cli_hint_rendering_excerpt.mjs`](contracts/cli_hint_rendering_excerpt.mjs)  
- Public Artifact Repository: `https://github.com/Tanral/tanral-paper-artifacts`  
- Permanent Zenodo Archive (Concept DOI, always latest): `https://doi.org/10.5281/zenodo.24735363`

> **Immediate Public Data Availability (Zero Request Wall)**:  
> Release `v1.1.10` archives **all 810 benchmark runs** (`427` online/ablation runs from `v1.0.1` + `383` controlled symmetric, counterbalanced follow-up isolation, container-isolated ParallACT v2, transatlantic WAN, live `SIGKILL`, and $N=3$ runs), **all 126,910 client egress proxy audit logs across 12 batches**, archived microbenchmark, local resilience, and real OS `SIGSTOP`/`SIGCONT` control-plane fencing JSONs (validated offline by `./verify_all.sh` Step 5 without requiring the closed-source server binary), the OpenAPI 3.1 contract, the **verbatim 134-line CLI hint-rendering excerpt** (`contracts/cli_hint_rendering_excerpt.mjs`), **both TLA+ specifications** (`TanralCoreProtocol.tla` for $N=3$ and `TanralAcceptProtocol.tla` for 2 agents) with **all 14 deterministic single-worker TLC raw output logs** (`tla/tlc_logs/*.out`) and standalone Python BFS verifiers, an **offline server-log invariant auditor across all 269 archived snapshots** (`tla/audit_server_logs.py`), a complete **64-file redaction manifest** (`REDACTIONS.md`), and zero-dependency offline verification scripts (`./verify_all.sh`, 9/9 checks).  
> Only the proprietary server implementation source code (and local benchmark drivers importing it directly) are withheld for commercial IP protection; non-commercial read-only access to the local offline server is available to editors and reviewers upon request.

---

## Transparency Matrix: What Is Open vs. What Is Not Open

| Component | Status | Exact Scope in Release `v1.1.10` |
|---|---|---|
| **Online & paired-ablation recomputation (427 runs)** | **Public** | [`experiments/reproduce_all_tables.py`](experiments/reproduce_all_tables.py) → [`reproduced_tables_v1.9.json`](experiments/reproduced_tables_v1.9.json) (byte-identical recomputation of online Tables, E1/E2/E3, paired `fail-closed` ablation, and 6 online egress logs = `55,583` entries) |
| **Controlled & follow-up recomputation (383 runs)** | **Public** | [`experiments/analyze_phase2.py`](experiments/analyze_phase2.py) → [`phase2_results_summary.json`](experiments/phase2_results_summary.json) (240-run symmetric 8-arm CooperBench matrix, 60-run counterbalanced `bare_mutex_sync` vs. `Tanral Clean` follow-up isolation cohort, 60-run container-isolated ParallACT v2 rerun, 8-pair transatlantic WAN, 5-pair live `SIGKILL`, 10-run $N=3$ live pilot, and 6 controlled egress logs = `71,327` entries) |
| **Offline sensitivity & $N=3$ replay audits** | **Public** | [`experiments/grade_serial_uncommitted_sensitivity.py`](experiments/grade_serial_uncommitted_sensitivity.py) ([`serial_uncommitted_sensitivity.json`](experiments/serial_uncommitted_sensitivity.json)) and [`experiments/grade_n3_individual_patches.py`](experiments/grade_n3_individual_patches.py) ([`n3_solo_replay_v25.json`](experiments/n3_solo_replay_v25.json)) |
| **Raw benchmark outputs, patches & event logs (810 runs)** | **Public** | [`experiments/runs/`](experiments/runs/) (all 15 batch directories totaling `810` runs + `12` egress audit logs totaling `126,910` entries + [`experiments/manifests/`](experiments/manifests/)). Across the archive, **64 run files** across 8 cohorts (`c3_paired_ablation`: 1; `parallact_20`: 6; `phase2_*`: 57) contain `[REDACTED...]` markers sanitizing API credentials, GCP project IDs, or proprietary `/opt/tanral` source excerpts while preserving every event count, patch, and grading JSON intact — see [`REDACTIONS.md`](REDACTIONS.md) for the complete file-by-file manifest. |
| **Loopback microbenchmarks, resilience & fencing JSONs** | **Public (archived JSONs)** | [`experiments/bench_control_plane_results.json`](experiments/bench_control_plane_results.json) (500 samples), [`experiments/bench_resilience_n3_results.json`](experiments/bench_resilience_n3_results.json) (10/10 WAL restarts, 20/20 scripted $N=3$ checks, 5/5 security checks), and [`experiments/bench_sigstop_fencing_results.json`](experiments/bench_sigstop_fencing_results.json) (10/10 real OS `SIGSTOP`/`SIGCONT` process-pause control-plane fencing trials returning HTTP 409; `./verify_all.sh` Step 5 asserts the archived JSON outputs without requiring the closed-source server binary) |
| **Protocol wire contracts & CLI hint formatter** | **Public** | [`contracts/schema.mjs`](contracts/schema.mjs), [`contracts/openapi.mjs`](contracts/openapi.mjs) (`21` endpoints, enums, payload validation), and [`contracts/cli_hint_rendering_excerpt.mjs`](contracts/cli_hint_rendering_excerpt.mjs) (verbatim 134-line CLI task-output formatter showing `bothHint`, `needHint`, `Quick diff check`, `TANRAL_NO_DIFF_HINT`, and dormant `selfCheckHint`/`reviewChecklist`) |
| **TLA+ specs, 14 TLC logs, BFS verifiers & 269-snapshot log auditor** | **Public** | [`tla/TanralCoreProtocol.tla`](tla/TanralCoreProtocol.tla) ($N=3$ core protocol, 7 `.cfg` files, [`tla/verify_core_bfs.py`](tla/verify_core_bfs.py)), [`tla/TanralAcceptProtocol.tla`](tla/TanralAcceptProtocol.tla) (2-agent companion spec, 7 `.cfg` files, [`tla/verify_tla_bfs.py`](tla/verify_tla_bfs.py)), all **14 raw `-workers 1` TLC outputs** in [`tla/tlc_logs/`](tla/tlc_logs/), and [`tla/audit_server_logs.py`](tla/audit_server_logs.py) (audits state-level invariants across all 269 archived server snapshots / 11 cohorts / 3,920 server events / 481 wait-for edges / 157/157 delivered convergences with 0 violations) |
| **Benchmark harness & bare-mutex reference server** | **Public** | [`experiments/bare_mutex_server.py`](experiments/bare_mutex_server.py), [`experiments/run_paper_c1.py`](experiments/run_paper_c1.py), [`experiments/run_e1e2_gcp.py`](experiments/run_e1e2_gcp.py), [`experiments/paper_egress_proxy.py`](experiments/paper_egress_proxy.py) |
| **`Tanral 2.5.6 (online)` & `Tanral 2.5.2 (offline)` server source** | **Closed** | Server implementation source code and Decision Engine vendor/model name are proprietary. Non-commercial read-only access to the local offline server is available to editors and reviewers upon request. |

---

## One-Command Offline Verification

Requires only **Python >= 3.10** and **Node.js >= 20** (zero third-party packages, zero credentials, zero network access):

```bash
./verify_all.sh
```

Or run individual checks from the repository root:

```bash
# 1. Verify SHA-256 checksums of core artifacts
sha256sum -c CHECKSUMS.sha256

# 2. Recompute all 427 online/ablation runs (Tables 8, 9, 11, App. A/B & 6 egress logs)
python3 experiments/reproduce_all_tables.py > /tmp/reproduced_check.json

# 3. Recompute all 383 controlled/follow-up runs (Tables 5, 6, 7, 10, 13 & 6 egress logs)
python3 experiments/analyze_phase2.py
python3 experiments/grade_serial_uncommitted_sensitivity.py --summary-only
python3 experiments/grade_n3_individual_patches.py --summary-only

# 4. Generate and inspect the OpenAPI 3.1.0 wire-protocol contract
node contracts/openapi.mjs > /tmp/tanral_openapi.json

# 5. Verify both TLA+ specs via standalone Python BFS & audit all 269 archived server snapshots
python3 tla/verify_core_bfs.py
python3 tla/verify_tla_bfs.py
python3 tla/audit_server_logs.py

# 6. (Optional, requires Java + tla2tools.jar from https://github.com/tlaplus/tlaplus/releases) Run official TLC (-workers 1; raw outputs archived in tla/tlc_logs/*.out)
java -cp tla2tools.jar tlc2.TLC -cleanup -workers 1 -config tla/CoreN3_NoCrash.cfg tla/TanralCoreProtocol.tla
java -cp tla2tools.jar tlc2.TLC -cleanup -workers 1 -config tla/CoreN3_CrashResume.cfg tla/TanralCoreProtocol.tla
java -cp tla2tools.jar tlc2.TLC -cleanup -workers 1 -config tla/CoreAblation5_CrashStrongConvergence.cfg tla/TanralCoreProtocol.tla
java -cp tla2tools.jar tlc2.TLC -cleanup -workers 1 -config tla/FullProtocol.cfg tla/TanralAcceptProtocol.tla
java -cp tla2tools.jar tlc2.TLC -cleanup -workers 1 -config tla/StrongConvergenceCounterexample.cfg tla/TanralAcceptProtocol.tla
```

---

## Notes on CooperBench Grader Defaults

Official CooperBench v0.0.19 grading (`cooperbench.eval.sandbox.test_merged`) uses `both_passed` on the grader-selected artifact (which permits `solo-agent1` fallback when one patch fails to apply). In our 60-run counterbalanced follow-up isolation study (`experiments/runs/phase2_v26_confirmatory/`), both `arm_bare_mutex_sync` and `arm3_local_clean` are graded symmetrically under both the unified committed shared-remote tip (`eval_origin_main.json`) and native working-tree pair merge (`eval.json`).

---

## Citation & License

- **Citation**: See [`CITATION.cff`](CITATION.cff).
- **License**: See [`LICENSE`](LICENSE) (Non-Commercial Academic Research & Verification License).
