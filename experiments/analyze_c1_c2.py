#!/root/tanral-lab/v25/cb/.venv/bin/python
"""Statistical & Diagnostic Analyzer for Tanral Paper C1 (Table 7) and C2 (Table 8).

Computes:
  - C1 Table 7: Official pass, strict clean/ident pass, conflict/non-conflict split,
    3-layer consistency (patch/tree/HEAD), downstream B pass rate, median wall clock,
    mean tokens & USD, Task-Pair Clustered Paired Bootstrap 95% CI (10,000 resamples),
    and pair-mean paired permutation / Wilcoxon signed-rank p-values.
  - C2 Table 8: W1/W2 window length quantiles (p25/p50/p75), in-window authoring rate,
    wall-clock attribution (author_overflow, rework, zero-rework downstream dev time),
    gate ledger (active/weak/broken/passed/failed_rounds/disputed/gave_up),
    and per-pair +k / -m bidirectional migration vs reference arm.
  - Egress allowlist audit summary from egress_audit.jsonl.
"""

import argparse
import json
import math
import random
import statistics
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

EXP_DIR = Path(__file__).resolve().parent


def _iso_to_ts(s: str | None) -> float | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def _quantile(vals: list[float], q: float) -> float | None:
    if not vals:
        return None
    xs = sorted(vals)
    pos = (len(xs) - 1) * q
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return xs[lo]
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def _clustered_bootstrap_ci(
    pair_deltas: list[float], n_boot: int = 10000, seed: int = 20261125
) -> tuple[float, float, float]:
    """Task-pair clustered paired bootstrap 95% CI on mean difference (percentage points)."""
    if not pair_deltas:
        return 0.0, 0.0, 0.0
    n = len(pair_deltas)
    mean_d = sum(pair_deltas) / n
    rng = random.Random(seed)
    boots = []
    for _ in range(n_boot):
        s = sum(pair_deltas[rng.randrange(n)] for _ in range(n)) / n
        boots.append(s)
    boots.sort()
    lo = boots[int(0.025 * n_boot)]
    hi = boots[int(0.975 * n_boot)]
    return round(mean_d * 100, 2), round(lo * 100, 2), round(hi * 100, 2)


def _paired_permutation_p(pair_deltas: list[float], n_perm: int = 10000, seed: int = 20261125) -> float:
    """Two-sided exact/Monte-Carlo sign-flip permutation test on task-pair mean deltas."""
    nz = [d for d in pair_deltas if abs(d) > 1e-12]
    if not nz:
        return 1.0
    obs = abs(sum(nz) / len(nz))
    rng = random.Random(seed)
    ge = 0
    for _ in range(n_perm):
        s = sum(d if rng.getrandbits(1) else -d for d in nz) / len(nz)
        if abs(s) >= obs - 1e-12:
            ge += 1
    return round((ge + 1) / (n_perm + 1), 4)


def _extract_c2_from_snapshot(snap: dict[str, Any]) -> dict[str, Any]:
    """Extract W1/W2 window durations, in-window completion, author overflow, rework, and gate ledger."""
    events = snap.get("events", [])
    tasks = snap.get("tasks", [])
    accepts = snap.get("accepts", [])

    # Infer upstream (t1) and downstream (t2) from wait_need/accept_ask relationships first,
    # falling back to task sequence order.
    t1 = t2 = None
    for e in events:
        if e.get("kind") == "accept_ask":
            det = e.get("detail") or {}
            if det.get("for") and e.get("task"):
                t2 = e.get("task")
                t1 = det.get("for")
                break
    if t1 is None or t2 is None:
        for e in events:
            if e.get("kind") == "wait_need":
                det = e.get("detail") or {}
                for_list = det.get("for") or []
                if for_list and e.get("task"):
                    t2 = e.get("task")
                    t1 = for_list[0]
                    break
    if t1 is None or t2 is None:
        t_by_seq = sorted(tasks, key=lambda x: x.get("seq", 0))
        t1 = t_by_seq[0]["id"] if len(t_by_seq) >= 1 else None
        t2 = t_by_seq[1]["id"] if len(t_by_seq) >= 2 else None

    def first_ts(kind: str, task: str | None = None) -> float | None:
        for e in events:
            if e.get("kind") == kind and (task is None or e.get("task") == task):
                return _iso_to_ts(e.get("at"))
        return None

    # W1: from B entering wait (wait_need or start_wait or accept_ask on t2) until A's first gate/done attempt
    w1_start = first_ts("wait_need", t2) or first_ts("start_wait", t2) or first_ts("accept_ask", t2)
    b_submit = first_ts("accept_submitted", t2)
    a_first_gate = min(
        [
            ts
            for ts in [
                first_ts("gate_accept_pending", t1),
                first_ts("gate_accept_failed", t1),
                first_ts("gate_accept_passed", t1),
                first_ts("done", t1),
            ]
            if ts is not None
        ],
        default=None,
    )
    a_done = first_ts("done", t1)
    b_done = first_ts("done", t2)
    a_accept_wait_start = first_ts("gate_accept_pending", t1)
    a_accept_wait_end = first_ts("accept_wait_released", t1)

    w1_len = round(a_first_gate - w1_start, 2) if (w1_start and a_first_gate and a_first_gate >= w1_start) else None
    w1_in_window = None
    if b_submit is not None and a_first_gate is not None:
        w1_in_window = (a_accept_wait_start is None) and (b_submit <= a_first_gate)

    author_overflow = 0.0
    if a_accept_wait_start and a_accept_wait_end and a_accept_wait_end >= a_accept_wait_start:
        author_overflow = round(a_accept_wait_end - a_accept_wait_start, 2)

    # Rework duration on A: from first gate_accept_failed on t1 until done on t1
    a_first_fail = first_ts("gate_accept_failed", t1)
    rework_a = round(a_done - a_first_fail, 2) if (a_first_fail and a_done and a_done >= a_first_fail) else 0.0

    # Downstream B pure dev duration after A finishes (t_B_done - t_A_done)
    b_pure_dev = round(b_done - a_done, 2) if (a_done and b_done and b_done >= a_done) else None

    # W2: from A done (converge_need) until B done
    w2_start = first_ts("converge_need", t1)
    w2_len = round(b_done - w2_start, 2) if (w2_start and b_done and b_done >= w2_start) else None
    a_submit_w2 = first_ts("accept_submitted", t1)
    b_accept_wait_start = first_ts("gate_accept_pending", t2)
    w2_in_window = None
    if a_submit_w2 is not None and b_done is not None:
        w2_in_window = (b_accept_wait_start is None) and (a_submit_w2 <= b_done)

    # Gate ledger: prefer accepts table, fallback to accept_added / accept_disputed / gate_accept_error events
    ev_counts = Counter(e.get("kind") for e in events)
    if accepts:
        acc_status = Counter(a.get("status") for a in accepts)
        checks_total = len(accepts)
    else:
        added = [e for e in events if e.get("kind") == "accept_added"]
        acc_status = Counter((e.get("detail") or {}).get("status", "unknown") for e in added)
        acc_status["disputed"] = ev_counts.get("accept_disputed", 0)
        checks_total = len(added)
    return {
        "w1_len_s": w1_len,
        "w1_in_window": w1_in_window,
        "w2_len_s": w2_len,
        "w2_in_window": w2_in_window,
        "author_overflow_s": author_overflow,
        "rework_a_s": rework_a,
        "b_pure_dev_s": b_pure_dev,
        "checks_total": checks_total,
        "checks_active": acc_status.get("active", 0),
        "checks_weak": acc_status.get("weak", 0),
        "checks_broken": acc_status.get("broken", 0),
        "checks_disputed": acc_status.get("disputed", 0),
        "gate_failed_rounds": ev_counts.get("gate_accept_failed", 0),
        "gate_passed": ev_counts.get("gate_accept_passed", 0),
        "gate_errors": ev_counts.get("gate_accept_error", 0),
        "accept_gave_up": ev_counts.get("accept_gave_up", 0),
        "regression_blocks": ev_counts.get("regression_blocked", 0),
        "scope_enforcement_failures": ev_counts.get("scope_enforcement_failure", 0),
    }


def load_runs(run_root: Path) -> dict[str, list[dict[str, Any]]]:
    by_arm: dict[str, list[dict[str, Any]]] = defaultdict(list)
    if not run_root.exists():
        return by_arm
    for res_file in sorted(run_root.glob("*/*/*/*/*/result.json")):
        ev_file = res_file.parent / "eval.json"
        if not ev_file.exists():
            continue
        res = json.loads(res_file.read_text())
        ev = json.loads(ev_file.read_text())
        snap_file = res_file.parent / "tanral_snapshot.json"
        c2 = _extract_c2_from_snapshot(json.loads(snap_file.read_text())) if snap_file.exists() else None
        arm_tag = res_file.parents[4].name
        merge_st = (ev.get("merge") or {}).get("status", "unknown")
        both_ok = bool(ev.get("both_passed", False))
        f1_ok = bool((ev.get("feature1") or {}).get("passed", False))
        f2_ok = bool((ev.get("feature2") or {}).get("passed", False))
        ag1 = res.get("agents", {}).get("agent1", {})
        ag2 = res.get("agents", {}).get("agent2", {})
        by_arm[arm_tag].append({
            "pair_id": res.get("pair_id"),
            "seed": res.get("seed"),
            "conflict": res.get("conflict"),
            "both_passed": both_ok,
            "strict_passed": both_ok and merge_st in ("clean", "identical"),
            "f1_passed": f1_ok,
            "f2_passed": f2_ok,
            "merge_status": merge_st,
            "patch_identical": bool(res.get("patch_identical")),
            "tree_identical": bool(res.get("tree_identical")),
            "head_identical": bool(res.get("head_identical")),
            "duration_seconds": float(res.get("duration_seconds", 0.0)),
            "total_cost": float(res.get("total_cost", 0.0)),
            "input_tokens": int(ag1.get("input_tokens", 0)) + int(ag2.get("input_tokens", 0)),
            "output_tokens": int(ag1.get("output_tokens", 0)) + int(ag2.get("output_tokens", 0)),
            "cache_read_tokens": int(ag1.get("cache_read_tokens", 0)) + int(ag2.get("cache_read_tokens", 0)),
            "had_error": bool(ag1.get("error") or ag2.get("error")),
            "c2": c2,
        })
    return by_arm


def _pair_means(rows: list[dict[str, Any]], key: str = "both_passed") -> dict[str, float]:
    buckets: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        buckets[r["pair_id"]].append(1.0 if r[key] else 0.0)
    return {pid: sum(vs) / len(vs) for pid, vs in buckets.items()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-prefix", required=True)
    ap.add_argument("--out-md", default=None)
    args = ap.parse_args()

    run_root = EXP_DIR / "runs" / args.run_prefix
    by_arm = load_runs(run_root)
    if not by_arm:
        raise SystemExit(f"No completed runs found under {run_root}")

    arm_order = [
        "arm1_baseline",
        "arm2_serial",
        "arm3_online256",
        "arm3_local_default",
        "arm4_serial_accept",
        "arm5a_accept_w1",
        "arm5b_accept_bidir",
    ]
    arms = [a for a in arm_order if a in by_arm] + [a for a in sorted(by_arm) if a not in arm_order]

    ref_arm2 = _pair_means(by_arm["arm2_serial"]) if "arm2_serial" in by_arm else {}
    ref_arm4 = _pair_means(by_arm["arm4_serial_accept"]) if "arm4_serial_accept" in by_arm else {}

    lines = [f"# Tanral Paper C1 / C2 Analysis Report (`{args.run_prefix}`)", ""]
    lines.append("## Table 7 — Confirmatory Six-Arm Main Results (Task-Pair Clustered)")
    lines.append("")
    lines.append(
        "| Arm | Runs | Official Pass | Conflict Pass | Non-Conflict | Strict Clean/Ident | "
        "Patch/Tree/HEAD Ident | Downstream B Pass | Med Wall (s) | Mean USD ($) | "
        "vs Arm2 (Clustered 95% CI, perm p) | vs Arm4 (Clustered 95% CI, perm p) |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|")

    report_json: dict[str, Any] = {"run_prefix": args.run_prefix, "c1": {}, "c2": {}}

    for arm in arms:
        rows = by_arm[arm]
        n = len(rows)
        off_p = sum(r["both_passed"] for r in rows)
        str_p = sum(r["strict_passed"] for r in rows)
        c_rows = [r for r in rows if r["conflict"] is True]
        nc_rows = [r for r in rows if r["conflict"] is False]
        c_p = sum(r["both_passed"] for r in c_rows)
        nc_p = sum(r["both_passed"] for r in nc_rows)
        p_id = sum(r["patch_identical"] for r in rows)
        t_id = sum(r["tree_identical"] for r in rows)
        h_id = sum(r["head_identical"] for r in rows)
        b_p = sum(r["f2_passed"] for r in rows)
        med_t = round(statistics.median(r["duration_seconds"] for r in rows), 1)
        mean_usd = round(sum(r["total_cost"] for r in rows) / n, 4)

        pm = _pair_means(rows)
        def cmp_str(ref: dict[str, float], ref_name: str) -> str:
            if arm == ref_name:
                return "baseline"
            common = sorted(set(pm) & set(ref))
            if not common:
                return "—"
            deltas = [pm[k] - ref[k] for k in common]
            d, lo, hi = _clustered_bootstrap_ci(deltas)
            pv = _paired_permutation_p(deltas)
            return f"{d:+.1f}pp [{lo:+.1f}, {hi:+.1f}], p={pv:.4f}"

        vs2 = cmp_str(ref_arm2, "arm2_serial")
        vs4 = cmp_str(ref_arm4, "arm4_serial_accept")
        lines.append(
            f"| `{arm}` | {n} | {off_p}/{n} ({100*off_p/n:.1f}%) | "
            f"{c_p}/{len(c_rows)} ({100*c_p/len(c_rows):.1f}%)" if c_rows else f"| `{arm}` | {n} | {off_p}/{n} ({100*off_p/n:.1f}%) | 0/0"
        )
        # Reconstruct cleanly without ternary bugs
        c_str = f"{c_p}/{len(c_rows)} ({100*c_p/len(c_rows):.1f}%)" if c_rows else "—"
        nc_str = f"{nc_p}/{len(nc_rows)} ({100*nc_p/len(nc_rows):.1f}%)" if nc_rows else "—"
        lines[-1] = (
            f"| `{arm}` | {n} | {off_p}/{n} ({100*off_p/n:.1f}%) | {c_str} | {nc_str} | "
            f"{str_p}/{n} ({100*str_p/n:.1f}%) | {p_id}/{t_id}/{h_id} ({100*p_id/n:.0f}%/{100*t_id/n:.0f}%/{100*h_id/n:.0f}%) | "
            f"{b_p}/{n} ({100*b_p/n:.1f}%) | {med_t:.1f}s | ${mean_usd:.3f} | {vs2} | {vs4} |"
        )
        report_json["c1"][arm] = {
            "runs": n,
            "official_pass": off_p,
            "official_pass_pct": round(100 * off_p / n, 2),
            "strict_pass": str_p,
            "conflict_pass": f"{c_p}/{len(c_rows)}",
            "nonconflict_pass": f"{nc_p}/{len(nc_rows)}",
            "patch_tree_head_ident": [p_id, t_id, h_id],
            "downstream_b_pass": b_p,
            "median_wall_s": med_t,
            "mean_usd": mean_usd,
            "mean_input_tokens": round(sum(r["input_tokens"] for r in rows) / n),
            "mean_output_tokens": round(sum(r["output_tokens"] for r in rows) / n),
            "mean_cache_read_tokens": round(sum(r["cache_read_tokens"] for r in rows) / n),
            "vs_arm2": vs2,
            "vs_arm4": vs4,
        }

    # C2 Diagnostic Table
    lines.extend(["", "## Table 8 — C2 Wait Windows, Wall-Clock Attribution & Gate Ledger", ""])
    lines.append(
        "| Arm | W1 p25/p50/p75 (s) | W1 In-Window Rate | W2 p50 (s) | Mean Author Overflow (s) | "
        "Mean Rework A (s) | Zero-Rework B Pure Dev p50 (s) | Checks (Act/Weak/Brk/Disp) | Gate Fail Rounds / Gave-Up |"
    )
    lines.append("|---|---|---|---|---:|---:|---:|---|---|")
    for arm in arms:
        c2_rows = [r["c2"] for r in by_arm[arm] if r["c2"] is not None]
        if not c2_rows:
            continue
        w1s = [c["w1_len_s"] for c in c2_rows if c["w1_len_s"] is not None]
        w2s = [c["w2_len_s"] for c in c2_rows if c["w2_len_s"] is not None]
        inw = [c["w1_in_window"] for c in c2_rows if c["w1_in_window"] is not None]
        ovf = [c["author_overflow_s"] for c in c2_rows]
        rwk = [c["rework_a_s"] for c in c2_rows]
        zr_b = [c["b_pure_dev_s"] for c in c2_rows if c["rework_a_s"] == 0 and c["b_pure_dev_s"] is not None]
        w1_str = (
            f"{_quantile(w1s, 0.25):.1f}/{_quantile(w1s, 0.5):.1f}/{_quantile(w1s, 0.75):.1f} (n={len(w1s)})"
            if w1s
            else "—"
        )
        inw_str = f"{sum(inw)}/{len(inw)} ({100*sum(inw)/len(inw):.1f}%)" if inw else "—"
        w2_str = f"{_quantile(w2s, 0.5):.1f} (n={len(w2s)})" if w2s else "—"
        zrb_str = f"{_quantile(zr_b, 0.5):.1f} (n={len(zr_b)})" if zr_b else "—"
        act = sum(c["checks_active"] for c in c2_rows)
        wk = sum(c["checks_weak"] for c in c2_rows)
        brk = sum(c["checks_broken"] for c in c2_rows)
        disp = sum(c["checks_disputed"] for c in c2_rows)
        gf = sum(c["gate_failed_rounds"] for c in c2_rows)
        gu = sum(c["accept_gave_up"] for c in c2_rows)
        lines.append(
            f"| `{arm}` | {w1_str} | {inw_str} | {w2_str} | {sum(ovf)/len(ovf):.1f} | "
            f"{sum(rwk)/len(rwk):.1f} | {zrb_str} | {act}/{wk}/{brk}/{disp} | {gf} / {gu} |"
        )
        report_json["c2"][arm] = {
            "w1_n": len(w1s),
            "w1_p50_s": round(_quantile(w1s, 0.5), 2) if w1s else None,
            "w1_in_window": f"{sum(inw)}/{len(inw)}" if inw else None,
            "mean_author_overflow_s": round(sum(ovf) / len(ovf), 2),
            "mean_rework_a_s": round(sum(rwk) / len(rwk), 2),
            "zero_rework_b_dev_p50_s": round(_quantile(zr_b, 0.5), 2) if zr_b else None,
            "checks": {"active": act, "weak": wk, "broken": brk, "disputed": disp},
            "gate_failed_rounds": gf,
            "accept_gave_up": gu,
        }

    # Egress audit summary
    audit_file = EXP_DIR / "egress_audit.jsonl"
    if audit_file.exists():
        allow_c: Counter[str] = Counter()
        block_c: Counter[str] = Counter()
        for line in audit_file.read_text().splitlines():
            if not line.strip():
                continue
            ev = json.loads(line)
            host = f"{ev.get('host', ev.get('target', '?'))}:{ev.get('port', '')}"
            if ev.get("action") == "allow":
                allow_c[host] += 1
            elif ev.get("action") == "block":
                block_c[host] += 1
        lines.extend(["", "## Airgap Egress Audit (`egress_audit.jsonl`)", ""])
        lines.append(f"- **Allowed**: {dict(allow_c)}")
        lines.append(f"- **Blocked**: {dict(block_c)}")
        report_json["egress_audit"] = {"allow": dict(allow_c), "block": dict(block_c)}

    md_text = "\n".join(lines) + "\n"
    print(md_text)
    out_md = Path(args.out_md) if args.out_md else (run_root / "analysis_c1_c2.md")
    out_md.write_text(md_text)
    (out_md.with_suffix(".json")).write_text(json.dumps(report_json, indent=2) + "\n")
    print(f"Saved report -> {out_md}")


if __name__ == "__main__":
    main()
