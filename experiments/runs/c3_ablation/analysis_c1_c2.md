# Tanral Paper C1 / C2 Analysis Report (`c3_ablation`)

## Table 7 — Confirmatory Six-Arm Main Results (Task-Pair Clustered)

| Arm | Runs | Official Pass | Conflict Pass | Non-Conflict | Strict Clean/Ident | Patch/Tree/HEAD Ident | Downstream B Pass | Med Wall (s) | Mean USD ($) | vs Arm2 (Clustered 95% CI, perm p) | vs Arm4 (Clustered 95% CI, perm p) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| `arm3_local_default__fail_closed` | 20 | 11/20 (55.0%) | 11/20 (55.0%) | — | 11/20 (55.0%) | 17/17/20 (85%/85%/100%) | 13/20 (65.0%) | 795.9s | $0.372 | — | — |

## Table 8 — C2 Wait Windows, Wall-Clock Attribution & Gate Ledger

| Arm | W1 p25/p50/p75 (s) | W1 In-Window Rate | W2 p50 (s) | Mean Author Overflow (s) | Mean Rework A (s) | Zero-Rework B Pure Dev p50 (s) | Checks (Act/Weak/Brk/Disp) | Gate Fail Rounds / Gave-Up |
|---|---|---|---|---:|---:|---:|---|---|
| `arm3_local_default__fail_closed` | 168.4/254.3/310.7 (n=20) | — | 339.0 (n=18) | 0.0 | 0.0 | 339.0 (n=18) | 0/0/0/0 | 0 / 0 |

## Airgap Egress Audit (`egress_audit.jsonl`)

- **Allowed**: {'api.tanral.com:443': 1052, 'aiplatform.googleapis.com:443': 5232, 'realtime.tanral.com:443': 289}
- **Blocked**: {'raw.githubusercontent.com:443': 731, 'huggingface.co:443': 63, 'pypi.org:443': 52, 'openaipublic.blob.core.windows.net:443': 18847, 'www.w3.org:443': 28, 'registry.npmjs.org:443': 14, 'static.crates.io:443': 93}
