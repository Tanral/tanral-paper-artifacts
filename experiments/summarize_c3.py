#!/root/tanral-lab/v25/cb/.venv/bin/python
"""Summarize C3-1 cross-model & cross-harness runs (Codex CLI + Claude Code + IsoQuant DeepSeek)."""
import argparse
import json
import random
import statistics
from datetime import datetime
from pathlib import Path
from typing import Any

EXP_DIR = Path(__file__).resolve().parent
PA = Path("/home/scbench/bench/parallact")
HM = "mixed-codexA-claudeB__deepseek-flash"
SCENARIOS = ["parallel_unaware", "sequential_AB_repo", "parallel_tanral_sched"]


def _iso_ts(s: str | None) -> float | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def _boot_ci(deltas: list[float], n_boot: int = 10000, seed: int = 20261125) -> tuple[float, float, float]:
    if not deltas:
        return 0.0, 0.0, 0.0
    n = len(deltas)
    mean_d = sum(deltas) / n
    rng = random.Random(seed)
    boots = sorted(sum(deltas[rng.randrange(n)] for _ in range(n)) / n for _ in range(n_boot))
    return round(mean_d * 100, 2), round(boots[int(0.025 * n_boot)] * 100, 2), round(boots[int(0.975 * n_boot)] * 100, 2)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default="paper-c3-20")
    ap.add_argument("--out-dir", default=str(EXP_DIR / "runs" / "c3_crossmodel"))
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    seeds = sorted((PA / "dataset" / args.label).glob("*/*.json"))
    iids = [json.loads(sf.read_text())["instance_id"] for sf in seeds]

    per_scen: dict[str, dict[str, dict[str, Any]]] = {s: {} for s in SCENARIOS}
    lines = [
        f"# C3-1 Cross-Model & Cross-Harness Summary (`{args.label}`, Codex CLI + Claude Code + IsoQuant DeepSeek)",
        "",
        "| Scenario | Graded | Official Pass | Strict Clean/Ident | Same Patch | F1 / F2 Pass | Med Wall (s) | Mean Input Tok | Mean Output Tok | vs `parallel_unaware` (95% CI) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    summary: dict[str, Any] = {"label": args.label, "total_pairs": len(iids), "scenarios": {}}

    for scen in SCENARIOS:
        rows = []
        for iid in iids:
            ev_path = PA / "eval_outputs" / "cb" / args.label / iid / f"{scen}.json"
            if not ev_path.exists():
                continue
            ev = json.loads(ev_path.read_text())
            man_path = PA / "run_outputs" / "custom" / HM / args.label / "contradictory" / iid / scen / "manifest.json"
            man = json.loads(man_path.read_text()) if man_path.exists() else {}
            out_path = man_path.parent / "outputs"
            same_patch = False
            if scen.startswith("sequential_"):
                same_patch = True
            elif (out_path / "A.patch").exists() and (out_path / "B.patch").exists():
                pa = (out_path / "A.patch").read_text()
                pb = (out_path / "B.patch").read_text()
                same_patch = bool(pa) and (pa == pb)
            t0, t1 = _iso_ts(man.get("started_at")), _iso_ts(man.get("finished_at"))
            wall = round(t1 - t0, 1) if (t0 and t1 and t1 >= t0) else 0.0
            ut = man.get("usage_total") or {}
            in_tok = int(ut.get("input_tokens") or 0) + int(ut.get("cache_read_tokens") or 0) + int(ut.get("cache_creation_tokens") or 0)
            out_tok = int(ut.get("output_tokens") or 0)
            merge_st = (ev.get("merge") or {}).get("status", "unknown")
            both_ok = bool(ev.get("both_passed", False))
            strict_ok = both_ok and merge_st in ("clean", "identical")
            row = {
                "iid": iid,
                "both_passed": both_ok,
                "strict_passed": strict_ok,
                "f1_passed": bool((ev.get("feature1") or {}).get("passed", False)),
                "f2_passed": bool((ev.get("feature2") or {}).get("passed", False)),
                "merge_status": merge_st,
                "same_patch": same_patch,
                "wall_s": wall,
                "input_tokens": in_tok,
                "output_tokens": out_tok,
            }
            rows.append(row)
            per_scen[scen][iid] = row

        n = len(rows)
        if not n:
            lines.append(f"| `{scen}` | 0 | — | — | — | — | — | — | — | — |")
            continue
        passed = sum(r["both_passed"] for r in rows)
        strict = sum(r["strict_passed"] for r in rows)
        same_n = sum(r["same_patch"] for r in rows)
        f1_n = sum(r["f1_passed"] for r in rows)
        f2_n = sum(r["f2_passed"] for r in rows)
        med_w = round(statistics.median(r["wall_s"] for r in rows), 1)
        mean_in = round(sum(r["input_tokens"] for r in rows) / n)
        mean_out = round(sum(r["output_tokens"] for r in rows) / n)

        ci_str = "baseline"
        if scen != "parallel_unaware" and per_scen["parallel_unaware"]:
            common = sorted(set(per_scen[scen]) & set(per_scen["parallel_unaware"]))
            if common:
                deltas = [(1.0 if per_scen[scen][k]["both_passed"] else 0.0) - (1.0 if per_scen["parallel_unaware"][k]["both_passed"] else 0.0) for k in common]
                d, lo, hi = _boot_ci(deltas)
                ci_str = f"{d:+.1f}pp [{lo:+.1f}, {hi:+.1f}]"

        lines.append(
            f"| `{scen}` | {n} | {passed}/{n} ({100*passed/n:.1f}%) | {strict}/{n} ({100*strict/n:.1f}%) | "
            f"{same_n}/{n} ({100*same_n/n:.1f}%) | {f1_n}/{n} / {f2_n}/{n} | {med_w:.1f}s | {mean_in:,} | {mean_out:,} | {ci_str} |"
        )
        summary["scenarios"][scen] = {
            "graded": n,
            "official_pass": passed,
            "strict_pass": strict,
            "same_patch": same_n,
            "f1_pass": f1_n,
            "f2_pass": f2_n,
            "median_wall_s": med_w,
            "mean_input_tokens": mean_in,
            "mean_output_tokens": mean_out,
            "vs_parallel_unaware": ci_str,
            "rows": rows,
        }

    md = "\n".join(lines) + "\n"
    (out_dir / "summary_c3_crossmodel.md").write_text(md)
    (out_dir / "summary_c3_crossmodel.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(md)
    print(f"Saved C3 summary -> {out_dir / 'summary_c3_crossmodel.md'}")


if __name__ == "__main__":
    main()
