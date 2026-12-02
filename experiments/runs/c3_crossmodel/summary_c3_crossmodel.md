# C3-1 Cross-Model & Cross-Harness Summary (`paper-c3-20`, Codex CLI + Claude Code + IsoQuant DeepSeek)

| Scenario | Graded | Official Pass | Strict Clean/Ident | Same Patch | F1 / F2 Pass | Med Wall (s) | Mean Input Tok | Mean Output Tok | vs `parallel_unaware` (95% CI) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `parallel_unaware` | 20 | 2/20 (10.0%) | 2/20 (10.0%) | 0/20 (0.0%) | 5/20 / 2/20 | 310.4s | 3,846,210 | 43,711 | baseline |
| `sequential_AB_repo` | 20 | 13/20 (65.0%) | 13/20 (65.0%) | 20/20 (100.0%) | 18/20 / 15/20 | 406.4s | 5,517,750 | 47,245 | +55.0pp [+35.0, +75.0] |
| `parallel_tanral_sched` | 20 | 12/20 (60.0%) | 12/20 (60.0%) | 18/20 (90.0%) | 16/20 / 13/20 | 415.6s | 6,410,986 | 55,096 | +50.0pp [+30.0, +70.0] |
