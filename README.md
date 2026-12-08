# Tanral Research Artifact (`v1.9`)

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24735363.svg)](https://doi.org/10.5281/zenodo.24735363)

**Manuscript**: *Tanral: A Cloud Control Plane for Coordinating Coding Agents Across Harnesses*  
(`Tanral：面向跨工具链编码智能体的云端协同控制面`)  
- Author: **Zidan Zhu** ([ORCID: `0009-0000-6891-574X`](https://orcid.org/0009-0000-6891-574X) · `zidan.zhu@uairi.org`)  
- Official Affiliation: **Universal Artificial Intelligence Research Institute Inc** (`Ringgold ID: 862690` · `ISNI: 0000 0005 3244 5976` / `0000000532445976`)  
- Full English arXiv Preprint PDF: [`manuscripts/tanral-preprint-en-v1.9.pdf`](manuscripts/tanral-preprint-en-v1.9.pdf)  
- Full Chinese Preprint Markdown: [`manuscripts/tanral-preprint-zh-v1.9.md`](manuscripts/tanral-preprint-zh-v1.9.md)  
- Publication-Grade Vector Figures (6 × PDF-1.4 / SVG + build scripts): [`figures/`](figures/)  
- Public Artifact Repository: `https://github.com/Tanral/tanral-paper-artifacts`  
- Permanent Zenodo Archive (Concept DOI, always latest): `https://doi.org/10.5281/zenodo.24735363`

> **Immediate Public Data Availability (Zero Request Wall)**:  
> **All experimental data, 427 archived run outputs & patches, 30 structured event logs, 6 client egress audit logs (55,583 entries), raw Table 8 latency samples, TLA+ models, OpenAPI 3.1 protocol contracts, and full table-recomputation scripts are immediately and publicly available in this repository**—NOT gated behind "data available upon reasonable request."  
> Only the proprietary server implementation source code is withheld for commercial IP protection (see the exact Open vs. Closed matrix below).

---

## Transparency Matrix: What Is Open vs. What Is Not Open

| Component | Status | Exact Scope in This Repository |
|---|---|---|
| **Main-table recomputation & statistical tests** | **Public (✅)** | [`experiments/reproduce_all_tables.py`](experiments/reproduce_all_tables.py) → [`reproduced_tables_v1.9.json`](experiments/reproduced_tables_v1.9.json) (byte-identical recomputation of Tables 4–7, E1/E2/E3, `16/14` & `19/18` sensitivities, Appendices A/B, and all 6 egress logs) |
| **Raw benchmark outputs, patches & event logs** | **Public (✅)** | [`experiments/runs/`](experiments/runs/) (`427` runs across `c1_30`, `e1e2_solo_matched`, `c3_crossmodel`, `c3_paired_ablation`, `c3_ablation`, `parallact_20`, `parallact_20_e3_clean`, `smoke2`), `6` client egress logs (`55,583` entries), and [`experiments/manifests/`](experiments/manifests/) |
| **Table 8 raw microbenchmark latency samples** | **Public (✅)** | [`experiments/bench_control_plane_results.json`](experiments/bench_control_plane_results.json) (all `50 / 100 / 5` raw sample arrays) |
| **Protocol wire contracts & OpenAPI 3.1 schema** | **Public (✅)** | [`contracts/schema.mjs`](contracts/schema.mjs) & [`contracts/openapi.mjs`](contracts/openapi.mjs) (`21` endpoints, enums, payload validation, SHA-256 contract digest) |
| **TLA+ formal specification & counterexample** | **Public (✅)** | [`tla/`](tla/) (`TanralAcceptProtocol.tla`, all `7` `.cfg` files, archived TLC trace `StrongConvergenceCounterexample.out`, and standalone Python BFS verifier [`tla/verify_tla_bfs.py`](tla/verify_tla_bfs.py)) |
| **Benchmark harness & verbatim prompts** | **Public (✅)** | [`experiments/run_paper_c1.py`](experiments/run_paper_c1.py), [`run_e1e2_gcp.py`](experiments/run_e1e2_gcp.py), [`paper_egress_proxy.py`](experiments/paper_egress_proxy.py), [`e3_strip_patch_note.md`](experiments/e3_strip_patch_note.md), and full Appendix C verbatim prompts |
| **`Tanral 2.5.6 (online)` hosted server source** | **Closed (❌)** | Hosted cloud service operated by the author team (`https://api.tanral.com` / `wss://realtime.tanral.com`; server-side semantic Decision Engine vendor/model not disclosed). Internal `tanral.json` environment labels normalized to `online-hosted`; agent-printed secrets redacted to `[REDACTED]`. |
| **`Tanral 2.5.2 (offline)` server source** | **Closed (❌)** | Local offline experimental control plane implementation is not open-sourced; this public package releases its OpenAPI 3.1 protocol contracts (`contracts/`), TLA+ model, and all Table 7–8 experimental artifacts & latency samples (non-commercial read-only inspection may be requested by academic peer reviewers via author correspondence). |
| **Raw CLI transcripts for Table 4 & E3** | **Not archived (❌)** | Table 4 archives all `60` grading JSONs, `60` manifests, and sanitized `origin_audit_summary.json`; E3 archives all `40` grading JSONs, patches, `e3_origin_audit_summary.json`, and egress log (no raw transcripts). |

---

## Artifact Inventory (Raw Data / Processed Data / Code)

| Category | Path | Description |
|---|---|---|
| **Manuscripts & Figures** | [`manuscripts/`](manuscripts/) & [`figures/`](figures/) | English arXiv PDF (`tanral-preprint-en-v1.9.pdf`), Chinese preprint (`tanral-preprint-zh-v1.9.md`), and all 6 PDF-1.4 / SVG vector figures + regeneration scripts |
| **Processed Summary** | [`experiments/reproduced_tables_v1.9.json`](experiments/reproduced_tables_v1.9.json) | Authoritative machine-readable table & statistical test output (SHA-256 locked in [`CHECKSUMS.sha256`](CHECKSUMS.sha256)) |
| **Raw Experimental Data** | [`experiments/runs/`](experiments/runs/) & [`experiments/egress_audit.jsonl`](experiments/egress_audit.jsonl) | `427` archived runs (`eval.json`, `result.json`, `.patch`, `tanral_events.json`, `manifest.json`) + `6` egress audit logs (`55,583` entries) |
| **Raw Microbench Samples** | [`experiments/bench_control_plane_results.json`](experiments/bench_control_plane_results.json) | Raw latency sample arrays backing Table 8 |
| **Frozen Manifests** | [`experiments/manifests/`](experiments/manifests/) | All `7` frozen task manifests and prior dev/smoke exposure split lists |
| **Formal & Protocol Specs** | [`tla/`](tla/) & [`contracts/`](contracts/) | TLA+ specification, `7` TLC configs, BFS verifier, and OpenAPI 3.1.0 contract generator |
| **Verification Scripts** | [`verify_all.sh`](verify_all.sh) & [`experiments/reproduce_all_tables.py`](experiments/reproduce_all_tables.py) | Zero-external-dependency offline verification (see [`requirements.txt`](requirements.txt)) |

---

## One-Command Offline Verification (Tier 1)

Requires only **Python ≥ 3.10** and **Node.js ≥ 20** (zero third-party packages, zero credentials, zero network access):

```bash
./verify_all.sh
```

Or run each verification step manually from the repository root:

```bash
# 1. Verify SHA-256 checksums of core artifacts
sha256sum -c CHECKSUMS.sha256

# 2. Back up archived JSON BEFORE running (the script writes back to experiments/reproduced_tables_v1.9.json),
#    then recompute ALL Tables 4-7, E1/E2/E3 sensitivities & 6 egress logs and verify byte-for-byte identity
cp experiments/reproduced_tables_v1.9.json /tmp/expected_reproduced_v1.9.json
python3 experiments/reproduce_all_tables.py > /tmp/reproduced_check.json
diff -u /tmp/expected_reproduced_v1.9.json /tmp/reproduced_check.json

# 3. Generate and inspect the OpenAPI 3.1.0 wire-protocol contract
node contracts/openapi.mjs > /tmp/tanral_openapi.json

# 4. Verify TLA+ finite state spaces (2,712 / 3,551 distinct states and 6-state counterexample)
python3 tla/verify_tla_bfs.py

# 5. (Optional, requires Java + tla2tools.jar from https://github.com/tlaplus/tlaplus/releases) Run official TLC
java -cp tla2tools.jar tlc2.TLC -cleanup -workers 2 -config tla/FullProtocol.cfg tla/TanralAcceptProtocol.tla
java -cp tla2tools.jar tlc2.TLC -cleanup -workers 1 -config tla/StrongConvergenceCounterexample.cfg tla/TanralAcceptProtocol.tla | grep -A 8 "Invariant SafetyStrongConvergence is violated"
```

---

## Citation & License

- **Citation**: See [`CITATION.cff`](CITATION.cff).
- **License**: See [`LICENSE`](LICENSE) (Non-Commercial Academic Research & Verification License).
