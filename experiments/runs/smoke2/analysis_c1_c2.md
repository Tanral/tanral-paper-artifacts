# Tanral Paper C1 / C2 Analysis Report (`smoke2`)

## Table 7 — Confirmatory Six-Arm Main Results (Task-Pair Clustered)

| Arm | Runs | Official Pass | Conflict Pass | Non-Conflict | Strict Clean/Ident | Patch/Tree/HEAD Ident | Downstream B Pass | Med Wall (s) | Mean USD ($) | vs Arm2 (Clustered 95% CI, perm p) | vs Arm4 (Clustered 95% CI, perm p) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| `arm1_baseline` | 2 | 1/2 (50.0%) | 1/1 (100.0%) | 0/1 (0.0%) | 1/2 (50.0%) | 0/0/1 (0%/0%/50%) | 1/2 (50.0%) | 780.0s | $0.624 | +50.0pp [+0.0, +100.0], p=1.0000 | +50.0pp [+0.0, +100.0], p=1.0000 |
| `arm2_serial` | 2 | 0/2 (0.0%) | 0/1 (0.0%) | 0/1 (0.0%) | 0/2 (0.0%) | 0/0/0 (0%/0%/0%) | 1/2 (50.0%) | 907.2s | $0.672 | baseline | +0.0pp [+0.0, +0.0], p=1.0000 |
| `arm3_online256` | 2 | 1/2 (50.0%) | 1/1 (100.0%) | 0/1 (0.0%) | 1/2 (50.0%) | 2/2/2 (100%/100%/100%) | 1/2 (50.0%) | 855.0s | $0.694 | +50.0pp [+0.0, +100.0], p=1.0000 | +50.0pp [+0.0, +100.0], p=1.0000 |
| `arm4_serial_accept` | 2 | 0/2 (0.0%) | 0/1 (0.0%) | 0/1 (0.0%) | 0/2 (0.0%) | 2/2/2 (100%/100%/100%) | 1/2 (50.0%) | 842.5s | $0.587 | +0.0pp [+0.0, +0.0], p=1.0000 | baseline |
| `arm5a_accept_w1` | 2 | 1/2 (50.0%) | 1/1 (100.0%) | 0/1 (0.0%) | 1/2 (50.0%) | 2/2/2 (100%/100%/100%) | 1/2 (50.0%) | 870.8s | $0.569 | +50.0pp [+0.0, +100.0], p=1.0000 | +50.0pp [+0.0, +100.0], p=1.0000 |
| `arm5b_accept_bidir` | 2 | 1/2 (50.0%) | 1/1 (100.0%) | 0/1 (0.0%) | 1/2 (50.0%) | 1/1/1 (50%/50%/50%) | 1/2 (50.0%) | 1104.8s | $0.348 | +50.0pp [+0.0, +100.0], p=1.0000 | +50.0pp [+0.0, +100.0], p=1.0000 |

## Table 8 — C2 Wait Windows, Wall-Clock Attribution & Gate Ledger

| Arm | W1 p25/p50/p75 (s) | W1 In-Window Rate | W2 p50 (s) | Mean Author Overflow (s) | Mean Rework A (s) | Zero-Rework B Pure Dev p50 (s) | Checks (Act/Weak/Brk/Disp) | Gate Fail Rounds / Gave-Up |
|---|---|---|---|---:|---:|---:|---|---|
| `arm4_serial_accept` | — | 0/2 (0.0%) | 355.2 (n=2) | 109.9 | 29.9 | 450.0 (n=1) | 2/0/1/0 | 2 / 0 |
| `arm5a_accept_w1` | 291.0/353.5/416.0 (n=2) | 2/2 (100.0%) | 293.5 (n=2) | 0.0 | 30.1 | 93.9 (n=1) | 2/0/1/0 | 1 / 0 |
| `arm5b_accept_bidir` | 303.9/323.7/343.4 (n=2) | 2/2 (100.0%) | 223.9 (n=1) | 0.0 | 36.5 | 223.9 (n=1) | 4/0/2/0 | 1 / 0 |

## Airgap Egress Audit (`egress_audit.jsonl`)

- **Allowed**: {'api.tanral.com:443': 75, 'aiplatform.googleapis.com:443': 258, 'realtime.tanral.com:443': 23}
- **Blocked**: {'raw.githubusercontent.com:443': 25}
