# Tanral Paper C1 / C2 Analysis Report (`c1_30`)

## Table 7 — Confirmatory Six-Arm Main Results (Task-Pair Clustered)

| Arm | Runs | Official Pass | Conflict Pass | Non-Conflict | Strict Clean/Ident | Patch/Tree/HEAD Ident | Downstream B Pass | Med Wall (s) | Mean USD ($) | vs Arm2 (Clustered 95% CI, perm p) | vs Arm4 (Clustered 95% CI, perm p) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| `arm1_baseline` | 30 | 8/30 (26.7%) | 4/20 (20.0%) | 4/10 (40.0%) | 7/30 (23.3%) | 0/0/15 (0%/0%/50%) | 9/30 (30.0%) | 846.0s | $0.479 | -30.0pp [-46.7, -13.3], p=0.0040 | -33.3pp [-60.0, -13.3], p=0.0612 |
| `arm2_serial` | 30 | 17/30 (56.7%) | 12/20 (60.0%) | 5/10 (50.0%) | 17/30 (56.7%) | 0/0/0 (0%/0%/0%) | 20/30 (66.7%) | 655.1s | $0.366 | baseline | +6.7pp [-13.3, +26.7], p=1.0000 |
| `arm3_online256` | 30 | 18/30 (60.0%) | 12/20 (60.0%) | 6/10 (60.0%) | 17/30 (56.7%) | 26/26/28 (87%/87%/93%) | 20/30 (66.7%) | 666.8s | $0.420 | +3.3pp [+0.0, +10.0], p=1.0000 | +6.7pp [-13.3, +26.7], p=1.0000 |
| `arm4_serial_accept` | 15 | 8/15 (53.3%) | 7/11 (63.6%) | 1/4 (25.0%) | 7/15 (46.7%) | 9/9/10 (60%/60%/67%) | 8/15 (53.3%) | 1164.2s | $0.499 | -6.7pp [-26.7, +13.3], p=1.0000 | baseline |
| `arm5a_accept_w1` | 15 | 5/15 (33.3%) | 4/11 (36.4%) | 1/4 (25.0%) | 5/15 (33.3%) | 14/14/15 (93%/93%/100%) | 6/15 (40.0%) | 1095.9s | $0.456 | -26.7pp [-46.7, -6.7], p=0.1253 | -20.0pp [-40.0, +0.0], p=0.2470 |
| `arm5b_accept_bidir` | 15 | 8/15 (53.3%) | 7/11 (63.6%) | 1/4 (25.0%) | 6/15 (40.0%) | 6/6/10 (40%/40%/67%) | 8/15 (53.3%) | 1259.9s | $0.518 | -6.7pp [-20.0, +0.0], p=1.0000 | +0.0pp [-26.7, +26.7], p=1.0000 |

## Table 8 — C2 Wait Windows, Wall-Clock Attribution & Gate Ledger

| Arm | W1 p25/p50/p75 (s) | W1 In-Window Rate | W2 p50 (s) | Mean Author Overflow (s) | Mean Rework A (s) | Zero-Rework B Pure Dev p50 (s) | Checks (Act/Weak/Brk/Disp) | Gate Fail Rounds / Gave-Up |
|---|---|---|---|---:|---:|---:|---|---|
| `arm4_serial_accept` | — | 0/15 (0.0%) | 252.6 (n=12) | 195.1 | 57.5 | 244.6 (n=6) | 10/1/2/5 | 8 / 0 |
| `arm5a_accept_w1` | 201.9/344.6/597.1 (n=14) | 14/15 (93.3%) | 227.0 (n=12) | 0.3 | 107.8 | 296.9 (n=4) | 11/0/2/4 | 12 / 0 |
| `arm5b_accept_bidir` | 161.9/221.3/632.1 (n=14) | 14/14 (100.0%) | 410.9 (n=7) | 0.0 | 51.1 | 411.0 (n=3) | 24/1/3/3 | 15 / 1 |

## Airgap Egress Audit (`egress_audit.jsonl`)

- **Allowed**: {'api.tanral.com:443': 1052, 'aiplatform.googleapis.com:443': 4691, 'realtime.tanral.com:443': 289}
- **Blocked**: {'raw.githubusercontent.com:443': 659, 'huggingface.co:443': 53, 'pypi.org:443': 51, 'openaipublic.blob.core.windows.net:443': 14392, 'www.w3.org:443': 16, 'registry.npmjs.org:443': 12, 'static.crates.io:443': 62}
