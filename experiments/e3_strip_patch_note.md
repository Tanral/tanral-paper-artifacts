# ParallACT v2 E3 Stripped-Reference Baseline Run Note

This note documents the exact workspace modification and operational boundaries of the E3 ParallACT v2 baseline re-run (`experiments/runs/parallact_20_e3_clean/`, 2026-12-01, `tanral-e3-16` `n2-standard-16`, `us-east1-b`).

## 1. Workspace Patch Applied on the Ephemeral E3 VM

To avoid inheriting upstream `remotes/origin/*` and Git `objects/info/alternates` from ParallACT's default `CachedCloneSource`, `workspace.py` on the E3 VM was patched to initialize each task checkout strictly at `<base_commit>`:

```bash
git init -q "$workdir"
git -C "$workdir" fetch --no-tags --depth=1 "$mirror_path" "$base_commit"  # fallback: full fetch of single commit SHA
git -C "$workdir" checkout -q FETCH_HEAD
git -C "$workdir" tag run_base HEAD
```

Pre-run checks confirmed on initialization: `remotes=''`, `objects/info/alternates` absent, `refs=['refs/tags/run_base']`, and `rev-list --all == rev-list HEAD`.

## 2. Scope & Known Limitations (Transparent Disclosure)

1. **Cross-batch comparison**: E3 re-ran only the two baselines (`parallel_unaware` and `sequential_AB_repo`, 40 runs) two days after the original `Tanral 2.5.6 (online)` batch (`parallact_20`). Because both baselines' wall-clock latency and token usage rose substantially in the E3 batch (+47%–83% wall-clock, +45%–56% input tokens), cross-batch efficiency comparisons against the original Tanral batch are invalid and omitted in `v1.8`.
2. **Host-level mirror directory**: E3 agents executed in per-task host directories rather than containers isolated from the host mirror cache directory.
3. **Audit summary flags (`e3_origin_audit_summary.json`)**: Across the 40 E3 runs, the transcript regex audit recorded `queried_origin_history=0/20` on both baselines, alongside `remotes_origin_exposed=1` (`flipt-io__flipt-c12967bc` in `parallel_unaware`) and `mirror_or_alternates_referenced=4` (`parallel_unaware`) / `7` (`sequential_AB_repo`). Because raw E3 transcripts were not archived prior to VM deletion, these 12 regex matches cannot be individually inspected post-hoc; accordingly, E3 is reported as a cross-batch sensitivity comparison rather than a container-isolated proof.
