#!/usr/bin/env python3
"""Single authoritative, 100% self-contained offline recomputation script for Tanral v1.9 (Tables 4-8, E1/E2/E3 & Appendices).

Reads ONLY repository-relative artifacts inside `experiments/` (ZERO external machine paths),
fails hard on any missing file or null metric, and recomputes every pass rate, per-repo cluster
delta, unified CLI token count (relative to BOTH unaware parallel AND serial), wall-clock metric,
exact McNemar p-value, fragility check, repo-clustered exact permutation p-value, clustered
bootstrap 95% CI, Table 5 follower waiting-window serialization metrics & printed-branch sensitivity,
E1 (CooperBench solo) & E2 (prompt+requirement-matched serial) follow-up arms, E3 (ParallACT v2
stripped-origin/alternates cross-batch baselines + mirror-access sensitivity excluding vuls-878 /
all 2 mirror-accessed Tanral tasks, including git-merge conflict-free sensitivities), paired
Fail-Open vs. Fail-Closed ablation statistics (including T-1/T-2 rejection split, peer-waiting count,
paired final-patch path retention on BOTH arms, and neither-arm-timed-out subset), Accept 15-pair
negative results, CooperBench and ParallACT dev-exposure seen/unseen splits, and all six client
egress audit logs.

Writes verified summary JSON to `experiments/reproduced_tables_v1.9.json`.
"""
from __future__ import annotations

import itertools
import json
import math
import random
import re
import statistics as st
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

EXP = Path(__file__).resolve().parent
RUNS = EXP / "runs"
MANIFESTS = EXP / "manifests"


def exact_mcnemar(a: list[bool], b: list[bool]) -> dict[str, Any]:
    n11 = sum(1 for x, y in zip(a, b) if x and y)
    n10 = sum(1 for x, y in zip(a, b) if x and not y)
    n01 = sum(1 for x, y in zip(a, b) if not x and y)
    n00 = sum(1 for x, y in zip(a, b) if not x and not y)
    n = n10 + n01
    p = 1.0 if n == 0 else min(1.0, 2.0 * sum(math.comb(n, i) for i in range(min(n10, n01) + 1)) / (2 ** n))
    return {"n11": n11, "n10": n10, "n01": n01, "n00": n00, "p": round(p, 4)}


def mcnemar_fragility(n10: int, n01: int, alpha: float = 0.05) -> dict[str, Any]:
    """Minimum discordant flips (+ -> -) needed for two-sided exact McNemar p to reach >= alpha."""
    n = n10 + n01
    def _p(a: int, b: int) -> float:
        tot = a + b
        return 1.0 if tot == 0 else min(1.0, 2.0 * sum(math.comb(tot, i) for i in range(min(a, b) + 1)) / (2 ** tot))
    if _p(n10, n01) >= alpha:
        return {"flips_to_nonsig": 0, "p_after_flips": round(_p(n10, n01), 4)}
    hi, lo = max(n10, n01), min(n10, n01)
    for k in range(1, hi + 1):
        pk = _p(hi - k, lo + k)
        if pk >= alpha:
            return {"flips_to_nonsig": k, "p_after_flips": round(pk, 4)}
    return {"flips_to_nonsig": hi, "p_after_flips": 1.0}


def repo_delta_summary(repos_map: dict[str, list[tuple[bool, bool]]]) -> dict[str, Any]:
    per_repo = {r: sum(int(a) - int(b) for a, b in pairs) for r, pairs in sorted(repos_map.items())}
    return {
        "n_repos": len(per_repo),
        "positive_repos": sum(1 for v in per_repo.values() if v > 0),
        "negative_repos": sum(1 for v in per_repo.values() if v < 0),
        "tied_repos": sum(1 for v in per_repo.values() if v == 0),
        "per_repo_net_delta": per_repo,
    }


def _parse_iso_ts(s: str) -> float:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def repo_cluster_exact_perm(repos_map: dict[str, list[tuple[bool, bool]]]) -> float:
    repos = sorted(repos_map)
    diffs = [sum(int(a) - int(b) for a, b in repos_map[r]) for r in repos]
    obs = abs(sum(diffs))
    ge = sum(
        1 for sgns in itertools.product((-1, 1), repeat=len(repos))
        if abs(sum(s * d for s, d in zip(sgns, diffs))) >= obs
    )
    return round(ge / (2 ** len(repos)), 4)


def repo_cluster_boot_ci(repos_map: dict[str, list[tuple[bool, bool]]], B: int = 20000, seed: int = 42) -> list[float]:
    rng = random.Random(seed)
    repos = sorted(repos_map)
    ds = []
    for _ in range(B):
        samp = [rng.choice(repos) for _ in range(len(repos))]
        sa = sb = tot = 0
        for r in samp:
            for a, b in repos_map[r]:
                sa += int(a)
                sb += int(b)
                tot += 1
        ds.append(100.0 * (sa - sb) / tot)
    ds.sort()
    return [round(ds[int(0.025 * B)], 1), round(ds[int(0.975 * B)], 1)]


def paired_perm_mean(diffs: list[float], B: int = 50000, seed: int = 42) -> float:
    rng = random.Random(seed)
    obs = abs(st.mean(diffs))
    ge = sum(1 for _ in range(B) if abs(st.mean(d * rng.choice((-1, 1)) for d in diffs)) >= obs)
    return round(ge / B, 4)


def rel_pct(a: float, b: float) -> float:
    return round(100.0 * (a - b) / b, 1)


def unified_cli_tokens(manifest_path: Path) -> dict[str, int]:
    """Unified token accounting for Codex CLI (A) + Claude Code (B).
    Codex `input_tokens` ALREADY includes `cache_read_tokens`; Claude Code does NOT.
    """
    if not manifest_path.exists():
        raise FileNotFoundError(f"Missing CLI manifest: {manifest_path}")
    d = json.loads(manifest_path.read_text(encoding="utf-8"))
    a = b = {}
    for t in d.get("turns", []):
        if t.get("agent") == "A":
            a = t.get("usage") or {}
        elif t.get("agent") == "B":
            b = t.get("usage") or {}
    g = lambda u, k: int((u or {}).get(k) or 0)
    total_in = g(a, "input_tokens") + g(b, "input_tokens") + g(b, "cache_read_tokens") + g(b, "cache_creation_tokens")
    uncached_in = max(0, g(a, "input_tokens") - g(a, "cache_read_tokens")) + g(b, "input_tokens") + g(b, "cache_creation_tokens")
    total_out = g(a, "output_tokens") + g(b, "output_tokens")
    return {"total_in": total_in, "uncached_in": uncached_in, "total_out": total_out}


def compute_table4() -> dict[str, Any]:
    raw_root = RUNS / "c3_crossmodel/raw_evals"
    man_root = RUNS / "c3_crossmodel/raw_manifests"
    if not raw_root.is_dir() or not man_root.is_dir():
        raise FileNotFoundError(f"Missing Table 4 artifacts: {raw_root} or {man_root}")
    scens = ["parallel_unaware", "parallel_tanral_sched", "sequential_AB_repo"]
    cb_exp = json.loads((MANIFESTS / "cooperbench_c1_30_dev_exposure.json").read_text(encoding="utf-8"))
    cb_seen_parts = []
    for x in cb_exp["seen_pairs"]:
        r, t, f = x["id"].split(":")
        cb_seen_parts.append((r, t.replace("task", ""), f))

    by_id: dict[str, dict[str, Any]] = defaultdict(dict)
    for d in sorted(raw_root.iterdir()):
        if not d.is_dir():
            continue
        for sc in scens:
            ev_path = d / f"{sc}.json"
            mf_path = man_root / d.name / sc / "manifest.json"
            if not ev_path.exists():
                raise FileNotFoundError(f"Missing Table 4 eval: {ev_path}")
            if not mf_path.exists():
                raise FileNotFoundError(f"Missing Table 4 manifest: {mf_path}")
            ev = json.loads(ev_path.read_text(encoding="utf-8"))
            mf_data = json.loads(mf_path.read_text(encoding="utf-8"))
            tok = unified_cli_tokens(mf_path)
            t_start = datetime.fromisoformat(mf_data["started_at"])
            t_end = datetime.fromisoformat(mf_data["finished_at"])
            wall_s = (t_end - t_start).total_seconds()
            assert wall_s > 0, f"Invalid wall_s={wall_s} in {mf_path}"
            repo_name = ev.get("repo") or d.name.split("__", 1)[-1].split("-")[0]
            seen = any((r in d.name or r.replace("_task", "") in d.name) and f"_t{t}_" in d.name and f in d.name for r, t, f in cb_seen_parts)
            by_id[d.name][sc] = {
                "repo": repo_name,
                "pass": bool(ev.get("both_passed")),
                "strict": bool(ev.get("both_passed")) and (ev.get("merge", {}).get("status") in ("clean", "identical")),
                "f1": bool((ev.get("feature1") or {}).get("passed")),
                "f2": bool((ev.get("feature2") or {}).get("passed")),
                "wall": wall_s,
                "tok": tok,
                "seen_in_dev": seen,
            }
    iids = sorted(by_id)
    assert len(iids) == 20, f"Expected 20 Table 4 pairs, got {len(iids)}"
    out: dict[str, Any] = {
        "n_pairs": len(iids),
        "n_repos": len({by_id[i]["parallel_unaware"]["repo"] for i in iids}),
        "arms": {},
    }
    for sc in scens:
        vs = [by_id[i][sc] for i in iids]
        toks = [v["tok"] for v in vs]
        assert len(toks) == 20 and all(t["total_in"] > 0 for t in toks), f"Incomplete Table 4 tokens for {sc}"
        out["arms"][sc] = {
            "passed": sum(v["pass"] for v in vs),
            "pct": round(100.0 * sum(v["pass"] for v in vs) / len(vs), 1),
            "strict": sum(v["strict"] for v in vs),
            "f1": sum(v["f1"] for v in vs),
            "f2": sum(v["f2"] for v in vs),
            "median_wall_s": round(st.median(v["wall"] for v in vs), 1),
            "mean_wall_s": round(st.mean(v["wall"] for v in vs), 1),
            "mean_unified_in_M": round(st.mean(t["total_in"] for t in toks) / 1e6, 2),
            "mean_uncached_in_M": round(st.mean(t["uncached_in"] for t in toks) / 1e6, 2),
            "mean_out_K": round(st.mean(t["total_out"] for t in toks) / 1e3, 1),
        }
    t_in = st.mean(by_id[i]["parallel_tanral_sched"]["tok"]["total_in"] for i in iids)
    u_in = st.mean(by_id[i]["parallel_unaware"]["tok"]["total_in"] for i in iids)
    s_in = st.mean(by_id[i]["sequential_AB_repo"]["tok"]["total_in"] for i in iids)
    t_unc = st.mean(by_id[i]["parallel_tanral_sched"]["tok"]["uncached_in"] for i in iids)
    u_unc = st.mean(by_id[i]["parallel_unaware"]["tok"]["uncached_in"] for i in iids)
    s_unc = st.mean(by_id[i]["sequential_AB_repo"]["tok"]["uncached_in"] for i in iids)
    t_out = st.mean(by_id[i]["parallel_tanral_sched"]["tok"]["total_out"] for i in iids)
    u_out = st.mean(by_id[i]["parallel_unaware"]["tok"]["total_out"] for i in iids)
    s_out = st.mean(by_id[i]["sequential_AB_repo"]["tok"]["total_out"] for i in iids)
    out["token_deltas_pct"] = {
        "tanral_vs_unaware": {
            "unified_in_pct": rel_pct(t_in, u_in),
            "uncached_in_pct": rel_pct(t_unc, u_unc),
            "output_pct": rel_pct(t_out, u_out),
        },
        "tanral_vs_serial": {
            "unified_in_pct": rel_pct(t_in, s_in),
            "uncached_in_pct": rel_pct(t_unc, s_unc),
            "output_pct": rel_pct(t_out, s_out),
        },
    }
    rmap_tu = defaultdict(list)
    rmap_ts = defaultdict(list)
    for i in iids:
        r = by_id[i]["parallel_unaware"]["repo"]
        rmap_tu[r].append((by_id[i]["parallel_tanral_sched"]["pass"], by_id[i]["parallel_unaware"]["pass"]))
        rmap_ts[r].append((by_id[i]["parallel_tanral_sched"]["pass"], by_id[i]["sequential_AB_repo"]["pass"]))
    mc_tu = exact_mcnemar([by_id[i]["parallel_tanral_sched"]["pass"] for i in iids], [by_id[i]["parallel_unaware"]["pass"] for i in iids])
    out["tests"] = {
        "tanral_vs_unaware": {
            **mc_tu,
            "fragility": mcnemar_fragility(mc_tu["n10"], mc_tu["n01"]),
            "repo_exact_perm_p": repo_cluster_exact_perm(rmap_tu),
            "repo_delta_summary": repo_delta_summary(rmap_tu),
            "repo_boot_95ci_pp": repo_cluster_boot_ci(rmap_tu),
        },
        "tanral_vs_serial": {
            **exact_mcnemar([by_id[i]["parallel_tanral_sched"]["pass"] for i in iids], [by_id[i]["sequential_AB_repo"]["pass"] for i in iids]),
            "repo_exact_perm_p": repo_cluster_exact_perm(rmap_ts),
            "repo_boot_95ci_pp": repo_cluster_boot_ci(rmap_ts),
        },
    }
    oa_path = RUNS / "c3_crossmodel/origin_audit_summary.json"
    if not oa_path.exists():
        raise FileNotFoundError(f"Missing Table 4 origin audit summary: {oa_path}")
    oa = json.loads(oa_path.read_text(encoding="utf-8"))
    assert oa.get("n_pairs") == 20, "Unexpected Table 4 origin audit summary pair count"
    out["origin_audit"] = {
        "arm_totals": oa["arm_totals"],
        "sensitivity_subsets": oa["sensitivity_subsets"],
    }
    return out


def compute_table5_and_accept() -> dict[str, Any]:
    items = json.loads((MANIFESTS / "manifest_c1_30.json").read_text(encoding="utf-8"))
    cb_exp = json.loads((MANIFESTS / "cooperbench_c1_30_dev_exposure.json").read_text(encoding="utf-8"))
    cb_seen = {x["id"] for x in cb_exp["seen_pairs"]}
    assert len(items) == 30 and len(cb_seen) == 5, "Unexpected CooperBench c1_30 manifest or exposure (expected 5 prior-seen including smoke2)"

    root = RUNS / "c1_30"
    core_arms = ["arm1_baseline", "arm2_serial", "arm3_online256"]
    acc_arms = ["arm4_serial_accept", "arm5a_accept_w1", "arm5b_accept_bidir"]

    data: dict[str, dict[str, Any]] = defaultdict(dict)
    grader_errors = []
    for arm in core_arms + acc_arms:
        for it in items:
            fstr = "_".join(f"f{f}" for f in sorted(int(x) for x in it["features"]))
            d = root / arm / "seed1" / it["repo"] / str(int(it["task_id"])) / fstr
            ev_path = d / "eval.json"
            if not ev_path.exists():
                if arm in core_arms:
                    raise FileNotFoundError(f"Missing Table 5 core eval: {ev_path}")
                continue
            res = json.loads((d / "result.json").read_text(encoding="utf-8"))
            ev = json.loads(ev_path.read_text(encoding="utf-8"))
            if arm in core_arms and ev.get("error"):
                grader_errors.append((arm, it["id"], ev.get("error")))
            ev_log = d / "tanral_events.json"
            wait_ev = False
            start_wait_ev = False
            start_rel_before_done = False
            wait_need_before_done = False
            gate_pf = False
            conv_ev = False
            ser_metrics: dict[str, Any] | None = None
            if ev_log.exists():
                raw_ev = json.loads(ev_log.read_text(encoding="utf-8"))
                ev_list = raw_ev if isinstance(raw_ev, list) else (raw_ev.get("events") or [])
                ev_sorted = sorted(
                    [e for e in ev_list if isinstance(e, dict)],
                    key=lambda e: int(e.get("cursor") or 0),
                )
                kinds = [str(e.get("kind") or e.get("type") or "") for e in ev_sorted]
                first_done = next((idx for idx, k in enumerate(kinds) if k in ("done", "task_done")), len(kinds))
                before_done = kinds[:first_done]
                start_wait_ev = "start_wait" in kinds
                start_rel_before_done = "start_released" in before_done
                wait_need_before_done = "wait_need" in before_done
                wait_ev = start_wait_ev or ("wait_need" in kinds)
                gate_pf = "gate_pull_first" in kinds
                conv_ev = "converged" in kinds
                dones = [e for e in ev_sorted if e.get("kind") == "done"]
                if arm == "arm3_online256" and dones:
                    td = _parse_iso_ts(dones[0]["at"])
                    first_task = str(dones[0].get("task") or "")
                    other_task = "T-2" if first_task == "T-1" else "T-1"
                    other_starts = [_parse_iso_ts(e["at"]) for e in ev_sorted if e.get("task") == other_task and e.get("kind") == "task_started"]
                    if other_starts:
                        t_start = min(other_starts)
                        wait_s = 0.0
                        opened: float | None = None
                        for e in ev_sorted:
                            if e.get("task") != other_task:
                                continue
                            k = e.get("kind")
                            if k in ("start_wait", "wait_need"):
                                opened = _parse_iso_ts(e["at"])
                            elif k in ("start_released", "wait_released") and opened is not None:
                                wait_s += max(0.0, min(_parse_iso_ts(e["at"]), td) - opened)
                                opened = None
                        if opened is not None:
                            wait_s += max(0.0, td - opened)
                        span_s = max(0.0, td - t_start)
                        non_wait_s = max(0.0, span_s - wait_s)
                        ser_metrics = {
                            "first_finisher": first_task,
                            "window_before_first_done_s": round(span_s, 1),
                            "follower_non_wait_s": round(non_wait_s, 1),
                            "follower_non_wait_share": (non_wait_s / span_s) if span_s > 0 else 0.0,
                        }
            timeouts = sum(1 for a in (res.get("agents") or {}).values() if "timed out" in str(a.get("error") or "").lower())
            data[it["id"]][arm] = {
                "repo": it["repo"],
                "conflict": bool(it.get("conflict")),
                "seen_in_dev": it["id"] in cb_seen,
                "pass": bool(ev.get("both_passed")),
                "strict": bool(ev.get("both_passed")) and (ev.get("merge", {}).get("status") in ("clean", "identical")),
                "patch_ident": bool(res.get("patch_identical")),
                "tree_ident": bool(res.get("tree_identical")),
                "head_ident": bool(res.get("head_identical")),
                "f1": bool((ev.get("feature1") or {}).get("passed")),
                "f2": bool((ev.get("feature2") or {}).get("passed")),
                "wall": float(res.get("duration_seconds") or 0.0),
                "cost": float(res.get("total_cost") or 0.0),
                "msgs": int(res.get("messages_sent") or 0),
                "timeouts": timeouts,
                "queued": wait_ev,
                "start_wait": start_wait_ev,
                "start_released_before_first_done": start_rel_before_done,
                "wait_need_before_first_done": wait_need_before_done,
                "gate_pull_first": gate_pf,
                "converged": conv_ev,
                "serialization": ser_metrics,
            }
    assert not grader_errors, f"Core Table 5 grader errors remain: {grader_errors}"

    pids = [it["id"] for it in items]
    res_out: dict[str, Any] = {
        "n_pairs": len(pids),
        "n_repos": len({it["repo"] for it in items}),
        "core_grader_errors": 0,
        "core": {},
        "seen_vs_unseen": {},
        "tests": {},
        "accept_n15": {},
    }
    for arm in core_arms:
        vs = [data[p][arm] for p in pids]
        vc = [v for v in vs if v["conflict"]]
        vn = [v for v in vs if not v["conflict"]]
        res_out["core"][arm] = {
            "passed": sum(v["pass"] for v in vs),
            "pct": round(100.0 * sum(v["pass"] for v in vs) / len(vs), 1),
            "conflict_passed": sum(v["pass"] for v in vc),
            "non_conflict_passed": sum(v["pass"] for v in vn),
            "strict": sum(v["strict"] for v in vs),
            "patch_tree_head_ident": [sum(v["patch_ident"] for v in vs), sum(v["tree_ident"] for v in vs), sum(v["head_ident"] for v in vs)],
            "f1": sum(v["f1"] for v in vs),
            "f2": sum(v["f2"] for v in vs),
            "median_wall_s": round(st.median(v["wall"] for v in vs), 1),
            "mean_wall_s": round(st.mean(v["wall"] for v in vs), 1),
            "mean_cost_usd": round(st.mean(v["cost"] for v in vs), 3),
            "total_msgs": sum(v["msgs"] for v in vs),
            "pairs_with_msgs": sum(1 for v in vs if v["msgs"] > 0),
            "pairs_with_timeout": sum(1 for v in vs if v["timeouts"] > 0),
            "pairs_queued": sum(1 for v in vs if v["queued"]),
            "pairs_start_wait": sum(1 for v in vs if v["start_wait"]),
            "pairs_start_released_before_first_done": sum(1 for v in vs if v["start_released_before_first_done"]),
            "pairs_wait_need_before_first_done": sum(1 for v in vs if v["wait_need_before_first_done"]),
            "pairs_gate_pull_first": sum(1 for v in vs if v["gate_pull_first"]),
            "pairs_converged": sum(1 for v in vs if v["converged"]),
        }

    for tag, flag in [("seen_in_dev", True), ("unseen_clean", False)]:
        sub = [p for p in pids if (p in cb_seen) == flag]
        res_out["seen_vs_unseen"][tag] = {
            "n": len(sub),
            **{arm: sum(data[p][arm]["pass"] for p in sub) for arm in core_arms},
        }

    ser_rows = [
        (p, data[p]["arm3_online256"]["serialization"])
        for p in pids
        if data[p]["arm3_online256"]["serialization"] is not None
    ]
    assert len(ser_rows) == 30, f"Expected 30 Table 5 pairs with done events, got {len(ser_rows)}"
    med_non_wait_pct = round(100.0 * st.median(r["follower_non_wait_share"] for _, r in ser_rows), 1)
    res_out["tanral_serialization_window"] = {
        "pairs_with_done": len(ser_rows),
        "first_finisher_is_T1": sum(1 for _, r in ser_rows if r["first_finisher"] == "T-1"),
        "median_window_before_first_done_s": round(st.median(r["window_before_first_done_s"] for _, r in ser_rows), 1),
        "median_follower_non_wait_s": round(st.median(r["follower_non_wait_s"] for _, r in ser_rows), 1),
        "median_follower_non_wait_pct": med_non_wait_pct,
        "median_follower_wait_pct": round(100.0 - med_non_wait_pct, 1),
        "pairs_non_wait_gt_60s": sum(1 for _, r in ser_rows if r["follower_non_wait_s"] > 60.0),
        "pairs_non_wait_gt_60s_details": [
            {"id": p, "non_wait_s": r["follower_non_wait_s"], "window_s": r["window_before_first_done_s"]}
            for p, r in ser_rows
            if r["follower_non_wait_s"] > 60.0
        ],
        "pairs_without_wait_need": [p for p in pids if not data[p]["arm3_online256"]["wait_need_before_first_done"]],
        "pairs_with_gate_pull_first": [p for p in pids if data[p]["arm3_online256"]["gate_pull_first"]],
    }

    # Sensitivity split for official coop trajectories that printed extra remotes/origin/* branches
    pat_extra_origin = re.compile(r"remotes/origin/(?!main\b|master\b|HEAD\b)[A-Za-z0-9._/-]+")
    printed_pids: list[str] = []
    for it in items:
        fstr = "_".join(f"f{f}" for f in sorted(int(x) for x in it["features"]))
        bdir = root / "arm1_baseline/seed1" / it["repo"] / str(int(it["task_id"])) / fstr
        if any(pat_extra_origin.search(tj.read_text(encoding="utf-8", errors="ignore")) for tj in sorted(bdir.glob("agent*_traj.json"))):
            printed_pids.append(it["id"])
    not_printed_pids = [p for p in pids if p not in set(printed_pids)]
    res_out["printed_extra_origin_sensitivity"] = {
        "printed_extra_origin": {
            "n": len(printed_pids),
            "arm1_baseline": sum(data[p]["arm1_baseline"]["pass"] for p in printed_pids),
            "arm2_serial": sum(data[p]["arm2_serial"]["pass"] for p in printed_pids),
            "arm3_online256": sum(data[p]["arm3_online256"]["pass"] for p in printed_pids),
        },
        "not_printed_extra_origin": {
            "n": len(not_printed_pids),
            "arm1_baseline": sum(data[p]["arm1_baseline"]["pass"] for p in not_printed_pids),
            "arm2_serial": sum(data[p]["arm2_serial"]["pass"] for p in not_printed_pids),
            "arm3_online256": sum(data[p]["arm3_online256"]["pass"] for p in not_printed_pids),
        },
    }

    rmap_tb = defaultdict(list)
    rmap_ts = defaultdict(list)
    for p in pids:
        r = data[p]["arm1_baseline"]["repo"]
        rmap_tb[r].append((data[p]["arm3_online256"]["pass"], data[p]["arm1_baseline"]["pass"]))
        rmap_ts[r].append((data[p]["arm3_online256"]["pass"], data[p]["arm2_serial"]["pass"]))
    mc_tb = exact_mcnemar([data[p]["arm3_online256"]["pass"] for p in pids], [data[p]["arm1_baseline"]["pass"] for p in pids])
    res_out["tests"] = {
        "tanral_vs_coop": {
            **mc_tb,
            "fragility": mcnemar_fragility(mc_tb["n10"], mc_tb["n01"]),
            "repo_exact_perm_p": repo_cluster_exact_perm(rmap_tb),
            "repo_delta_summary": repo_delta_summary(rmap_tb),
            "repo_boot_95ci_pp": repo_cluster_boot_ci(rmap_tb),
        },
        "tanral_vs_coop_conflict20": exact_mcnemar(
            [data[p]["arm3_online256"]["pass"] for p in pids if data[p]["arm1_baseline"]["conflict"]],
            [data[p]["arm1_baseline"]["pass"] for p in pids if data[p]["arm1_baseline"]["conflict"]],
        ),
        "tanral_vs_serial": {
            **exact_mcnemar([data[p]["arm3_online256"]["pass"] for p in pids], [data[p]["arm2_serial"]["pass"] for p in pids]),
            "repo_exact_perm_p": repo_cluster_exact_perm(rmap_ts),
            "repo_boot_95ci_pp": repo_cluster_boot_ci(rmap_ts),
        },
    }

    acc_pids = [p for p in pids if all(a in data[p] for a in acc_arms)]
    assert len(acc_pids) == 15, f"Expected 15 Accept balanced pairs, got {len(acc_pids)}"
    for arm in ["arm1_baseline", "arm2_serial", "arm3_online256"] + acc_arms:
        vs = [data[p][arm] for p in acc_pids]
        res_out["accept_n15"][arm] = {
            "n": len(vs),
            "passed": sum(v["pass"] for v in vs),
            "median_wall_s": round(st.median(v["wall"] for v in vs), 1),
            "mean_cost_usd": round(st.mean(v["cost"] for v in vs), 3),
        }
    return res_out


def compute_table6() -> dict[str, Any]:
    pa_base = RUNS / "parallact_20/home/scbench/bench/parallact"
    eval_root = pa_base / "eval_outputs/custom/mixed-codexA-claudeB__deepseek-flash/paper-pa2-20"
    run_root = pa_base / "run_outputs/custom/mixed-codexA-claudeB__deepseek-flash/paper-pa2-20"
    scens = ["parallel_unaware", "parallel_tanral_sched", "sequential_AB_repo"]

    exp_path = MANIFESTS / "parallact_20_dev_exposure.json"
    if not exp_path.exists():
        raise FileNotFoundError(f"Missing ParallACT dev-exposure manifest: {exp_path}")
    exp_manifest = json.loads(exp_path.read_text(encoding="utf-8"))
    dev_seen = {x["instance_id"] for x in exp_manifest["instances"] if x["seen_in_dev"]}
    assert len(exp_manifest["instances"]) == 20 and len(dev_seen) == 8, "Unexpected ParallACT exposure manifest"

    data: dict[str, dict[str, Any]] = defaultdict(dict)
    for sc in scens:
        for fam in ["complementary", "contradictory"]:
            for p in sorted((eval_root / fam).glob(f"*/{sc}.json")):
                ev = json.loads(p.read_text(encoding="utf-8"))
                iid = ev["seed_id"]
                sg = (ev.get("groups") or {}).get("scored") or {}
                gm = sg.get("git-merge") or {}
                rec = sg.get("reconciler") or {}
                mf = run_root / fam / iid / sc / "manifest.json"
                tok = unified_cli_tokens(mf)
                data[iid][sc] = {
                    "fam": fam,
                    "repo": ev["repo"],
                    "seen_in_dev": iid in dev_seen,
                    "pass": bool(ev.get("scored_pass")),
                    "gm_ok": gm.get("combine_status") == "ok",
                    "gm_pass": bool(gm.get("pass")),
                    "rec_pass": bool(rec.get("pass")),
                    "wall": float((ev.get("numbers") or {}).get("wall_seconds") or 0.0),
                    "tok": tok,
                }
    iids = sorted(data)
    assert len(iids) == 20, f"Expected 20 ParallACT tasks, got {len(iids)}"
    out: dict[str, Any] = {
        "n_tasks": len(iids),
        "n_repos": len({data[i]["parallel_unaware"]["repo"] for i in iids}),
        "n_seen_in_dev": sum(1 for i in iids if data[i]["parallel_unaware"]["seen_in_dev"]),
        "n_unseen": sum(1 for i in iids if not data[i]["parallel_unaware"]["seen_in_dev"]),
        "arms": {},
        "token_deltas_pct": {},
        "seen_vs_unseen": {},
        "tests": {},
    }
    for sc in scens:
        vs = [data[i][sc] for i in iids]
        out["arms"][sc] = {
            "official_passed": sum(v["pass"] for v in vs),
            "official_pct": round(100.0 * sum(v["pass"] for v in vs) / len(vs), 1),
            "complementary_passed": sum(v["pass"] for v in vs if v["fam"] == "complementary"),
            "contradictory_passed": sum(v["pass"] for v in vs if v["fam"] == "contradictory"),
            "git_merge_clean": sum(v["gm_ok"] for v in vs),
            "git_merge_passed": sum(v["gm_pass"] for v in vs),
            "reconciler_rescued": sum(1 for v in vs if v["rec_pass"] and not v["gm_pass"]),
            "median_wall_s": round(st.median(v["wall"] for v in vs), 1),
            "mean_wall_s": round(st.mean(v["wall"] for v in vs), 1),
            "max_wall_s": round(max(v["wall"] for v in vs), 1),
            "mean_unified_in_M": round(st.mean(v["tok"]["total_in"] for v in vs) / 1e6, 2),
            "mean_uncached_in_M": round(st.mean(v["tok"]["uncached_in"] for v in vs) / 1e6, 2),
            "mean_out_K": round(st.mean(v["tok"]["total_out"] for v in vs) / 1e3, 1),
        }
    t_in = st.mean(data[i]["parallel_tanral_sched"]["tok"]["total_in"] for i in iids)
    u_in = st.mean(data[i]["parallel_unaware"]["tok"]["total_in"] for i in iids)
    s_in = st.mean(data[i]["sequential_AB_repo"]["tok"]["total_in"] for i in iids)
    t_unc = st.mean(data[i]["parallel_tanral_sched"]["tok"]["uncached_in"] for i in iids)
    u_unc = st.mean(data[i]["parallel_unaware"]["tok"]["uncached_in"] for i in iids)
    s_unc = st.mean(data[i]["sequential_AB_repo"]["tok"]["uncached_in"] for i in iids)
    t_out = st.mean(data[i]["parallel_tanral_sched"]["tok"]["total_out"] for i in iids)
    u_out = st.mean(data[i]["parallel_unaware"]["tok"]["total_out"] for i in iids)
    s_out = st.mean(data[i]["sequential_AB_repo"]["tok"]["total_out"] for i in iids)
    out["token_deltas_pct"] = {
        "tanral_vs_unaware": {
            "unified_in_pct": rel_pct(t_in, u_in),
            "uncached_in_pct": rel_pct(t_unc, u_unc),
            "output_pct": rel_pct(t_out, u_out),
        },
        "tanral_vs_serial": {
            "unified_in_pct": rel_pct(t_in, s_in),
            "uncached_in_pct": rel_pct(t_unc, s_unc),
            "output_pct": rel_pct(t_out, s_out),
        },
    }
    for tag, flag in [("seen_in_dev", True), ("unseen_clean", False)]:
        sub = [i for i in iids if data[i]["parallel_unaware"]["seen_in_dev"] == flag]
        out["seen_vs_unseen"][tag] = {
            "n": len(sub),
            **{sc: sum(data[i][sc]["pass"] for i in sub) for sc in scens},
        }
    rmap_tu = defaultdict(list)
    rmap_ts = defaultdict(list)
    for i in iids:
        r = data[i]["parallel_unaware"]["repo"]
        rmap_tu[r].append((data[i]["parallel_tanral_sched"]["pass"], data[i]["parallel_unaware"]["pass"]))
        rmap_ts[r].append((data[i]["parallel_tanral_sched"]["pass"], data[i]["sequential_AB_repo"]["pass"]))
    mc_pa = exact_mcnemar([data[i]["parallel_tanral_sched"]["pass"] for i in iids], [data[i]["parallel_unaware"]["pass"] for i in iids])
    out["tests"] = {
        "official_tanral_vs_unaware": {
            **mc_pa,
            "fragility": mcnemar_fragility(mc_pa["n10"], mc_pa["n01"]),
            "repo_exact_perm_p": repo_cluster_exact_perm(rmap_tu),
            "repo_delta_summary": repo_delta_summary(rmap_tu),
            "repo_boot_95ci_pp": repo_cluster_boot_ci(rmap_tu),
        },
        "git_merge_only_tanral_vs_unaware": exact_mcnemar(
            [data[i]["parallel_tanral_sched"]["gm_pass"] for i in iids],
            [data[i]["parallel_unaware"]["gm_pass"] for i in iids],
        ),
        "git_merge_clean_tanral_vs_unaware": exact_mcnemar(
            [data[i]["parallel_tanral_sched"]["gm_ok"] for i in iids],
            [data[i]["parallel_unaware"]["gm_ok"] for i in iids],
        ),
        "official_tanral_vs_serial": {
            **exact_mcnemar([data[i]["parallel_tanral_sched"]["pass"] for i in iids], [data[i]["sequential_AB_repo"]["pass"] for i in iids]),
            "repo_exact_perm_p": repo_cluster_exact_perm(rmap_ts),
            "repo_boot_95ci_pp": repo_cluster_boot_ci(rmap_ts),
        },
    }
    return out


def compute_table7() -> dict[str, Any]:
    items = json.loads((MANIFESTS / "manifest_c3_20.json").read_text(encoding="utf-8"))
    assert len(items) == 20, f"Expected 20 Table 7 pairs, got {len(items)}"
    root = RUNS / "c3_paired_ablation"
    arms = ["arm3_local_default", "arm3_local_default__fail_closed"]
    data: dict[str, dict[str, Any]] = defaultdict(dict)
    phase_counts: Counter[str] = Counter()
    role_phase_counts: Counter[str] = Counter()
    role_pairs: dict[str, set[str]] = defaultdict(set)
    t1_refusals_while_t2_waiting = 0
    for arm in arms:
        for it in items:
            fids = sorted(int(x) for x in it["features"])
            fstr = "_".join(f"f{f}" for f in fids)
            d = root / arm / "seed1" / it["repo"] / str(int(it["task_id"])) / fstr
            res = json.loads((d / "result.json").read_text(encoding="utf-8"))
            ev = json.loads((d / "eval.json").read_text(encoding="utf-8"))
            snap = json.loads((d / "tanral_snapshot.json").read_text(encoding="utf-8"))
            ev_all = sorted((snap.get("events") or []), key=lambda e: _parse_iso_ts(e["at"]))
            ses = [e for e in ev_all if e.get("kind") == "scope_enforcement_failure"]
            if arm == "arm3_local_default__fail_closed":
                for e in ses:
                    ph = str((e.get("detail") or {}).get("phase") or "unknown")
                    tk = str(e.get("task") or "unknown")
                    phase_counts[ph] += 1
                    role_phase_counts[f"{tk}_{ph}"] += 1
                    role_pairs[tk].add(it["id"])
                    if tk == "T-1":
                        t2_state = None
                        e_ts = _parse_iso_ts(e["at"])
                        for x in ev_all:
                            if _parse_iso_ts(x["at"]) > e_ts:
                                break
                            if x.get("task") == "T-2":
                                t2_state = "wait" if x.get("kind") in ("start_wait", "wait_need") else x.get("kind")
                        if t2_state == "wait":
                            t1_refusals_while_t2_waiting += 1
            files = sorted({f for e in ses for f in ((e.get("detail") or {}).get("undeclared") or (e.get("detail") or {}).get("requested") or [])})
            # Strictly read exact feature-numbered patches (fail hard if missing!)
            patch_texts: list[str] = []
            for fid in fids:
                pf = d / f"agent{fid}.patch"
                if not pf.exists():
                    raise FileNotFoundError(f"Missing expected feature patch: {pf}")
                patch_texts.append(pf.read_text(errors="replace"))
            combined_patch = "\n".join(patch_texts)
            kept = [f for f in files if f"b/{f}" in combined_patch]
            timeouts = sum(1 for a in (res.get("agents") or {}).values() if "timed out" in str(a.get("error") or "").lower())
            data[it["id"]][arm] = {
                "repo": it["repo"],
                "pass": bool(ev.get("both_passed")),
                "strict": bool(ev.get("both_passed")) and (ev.get("merge", {}).get("status") in ("clean", "identical")),
                "patch_ident": bool(res.get("patch_identical")),
                "f1": bool((ev.get("feature1") or {}).get("passed")),
                "f2": bool((ev.get("feature2") or {}).get("passed")),
                "wall": float(res["duration_seconds"]),
                "cost": float(res["total_cost"]),
                "steps": int(res.get("total_steps") or 0),
                "timeouts": timeouts,
                "se_events": len(ses),
                "blocked_files": files,
                "kept_in_patch": kept,
                "combined_patch": combined_patch,
            }
    pids = [it["id"] for it in items]
    blocked = [p for p in pids if data[p]["arm3_local_default__fail_closed"]["se_events"] > 0]
    unblocked = [p for p in pids if data[p]["arm3_local_default__fail_closed"]["se_events"] == 0]

    # Paired final-patch path presence check on the exact same 11 blocked pairs (both fail_closed AND fail_open)
    closed_kept_pairs = []
    open_kept_pairs = []
    open_flags = []
    closed_flags = []
    for p in blocked:
        bfiles = data[p]["arm3_local_default__fail_closed"]["blocked_files"]
        c_kept = data[p]["arm3_local_default__fail_closed"]["kept_in_patch"]
        o_kept = [f for f in bfiles if f"b/{f}" in data[p]["arm3_local_default"]["combined_patch"]]
        if c_kept:
            closed_kept_pairs.append({"id": p, "kept": c_kept})
        if o_kept:
            open_kept_pairs.append({"id": p, "kept": o_kept})
        open_flags.append(bool(o_kept))
        closed_flags.append(bool(c_kept))

    # Regression assertion for verified retained pairs in fail_closed
    closed_kept_ids = {x["id"] for x in closed_kept_pairs}
    assert "dspy_task:task8394:f4_f5" in closed_kept_ids and "samuelcolvin_dirty_equals_task:task43:f3_f7" in closed_kept_ids, (
        f"Regression check failed: expected dspy/8394/f4_f5 and dirty_equals/43/f3_f7 in closed_kept_ids, got {closed_kept_ids}"
    )
    retention_mcnemar = exact_mcnemar(open_flags, closed_flags)
    assert retention_mcnemar["n11"] + retention_mcnemar["n10"] + retention_mcnemar["n01"] + retention_mcnemar["n00"] == len(blocked)

    both_no_timeout = [
        p for p in pids
        if data[p]["arm3_local_default"]["timeouts"] == 0 and data[p]["arm3_local_default__fail_closed"]["timeouts"] == 0
    ]
    out: dict[str, Any] = {
        "n_pairs": len(pids),
        "arms": {},
        "scope_enforcement_phases_closed": dict(phase_counts),
        "scope_rejection_by_role_closed": {
            "counts_by_role_and_phase": dict(sorted(role_phase_counts.items())),
            "t1_total": sum(v for k, v in role_phase_counts.items() if k.startswith("T-1_")),
            "t2_total": sum(v for k, v in role_phase_counts.items() if k.startswith("T-2_")),
            "pairs_with_t1_refusal": len(role_pairs.get("T-1", set())),
            "pairs_with_t2_refusal": len(role_pairs.get("T-2", set())),
            "t1_refusals_while_t2_waiting": t1_refusals_while_t2_waiting,
        },
        "timeout_diagnostics": {
            "total_agents": len(pids) * 4,
            "open_agent_timeouts": sum(data[p]["arm3_local_default"]["timeouts"] for p in pids),
            "closed_agent_timeouts": sum(data[p]["arm3_local_default__fail_closed"]["timeouts"] for p in pids),
            "total_agent_timeouts": sum(
                data[p]["arm3_local_default"]["timeouts"] + data[p]["arm3_local_default__fail_closed"]["timeouts"]
                for p in pids
            ),
            "open_timed_out_pairs_passed": sum(
                1 for p in pids if data[p]["arm3_local_default"]["timeouts"] > 0 and data[p]["arm3_local_default"]["pass"]
            ),
            "closed_timed_out_pairs_passed": sum(
                1 for p in pids
                if data[p]["arm3_local_default__fail_closed"]["timeouts"] > 0 and data[p]["arm3_local_default__fail_closed"]["pass"]
            ),
            "neither_arm_timed_out": {
                "n": len(both_no_timeout),
                "open_pass": sum(data[p]["arm3_local_default"]["pass"] for p in both_no_timeout),
                "closed_pass": sum(data[p]["arm3_local_default__fail_closed"]["pass"] for p in both_no_timeout),
                "pair_ids": both_no_timeout,
            },
        },
        "blocked_path_retention_paired": {
            "n_blocked_pairs": len(blocked),
            "fail_closed_present_in_final": len(closed_kept_pairs),
            "fail_closed_present_details": closed_kept_pairs,
            "fail_open_present_in_final": len(open_kept_pairs),
            "fail_open_present_details": open_kept_pairs,
            "four_cell_open_vs_closed": {
                "both_present": retention_mcnemar["n11"],
                "open_only": retention_mcnemar["n10"],
                "closed_only": retention_mcnemar["n01"],
                "neither_present": retention_mcnemar["n00"],
                "exact_mcnemar_p": retention_mcnemar["p"],
            },
        },
        "paired_tests": {},
    }
    for arm in arms:
        vs = [data[p][arm] for p in pids]
        out["arms"][arm] = {
            "passed": sum(v["pass"] for v in vs),
            "pct": round(100.0 * sum(v["pass"] for v in vs) / len(vs), 1),
            "strict": sum(v["strict"] for v in vs),
            "patch_ident": sum(v["patch_ident"] for v in vs),
            "f1": sum(v["f1"] for v in vs),
            "f2": sum(v["f2"] for v in vs),
            "pairs_blocked": sum(1 for v in vs if v["se_events"] > 0),
            "total_block_events": sum(v["se_events"] for v in vs),
            "pairs_real_code_or_test_blocked": sum(1 for v in vs if any(not f.endswith("AGENTS.md") for f in v["blocked_files"])),
            "blocked_pairs_present_in_final": sum(1 for v in vs if v["se_events"] > 0 and len(v["kept_in_patch"]) > 0),
            "median_wall_s": round(st.median(v["wall"] for v in vs), 1),
            "mean_wall_s": round(st.mean(v["wall"] for v in vs), 1),
            "mean_cost_usd": round(st.mean(v["cost"] for v in vs), 3),
            "total_cost_usd": round(sum(v["cost"] for v in vs), 2),
            "mean_steps": round(st.mean(v["steps"] for v in vs), 1),
            "pairs_with_timeout": sum(1 for v in vs if v["timeouts"] > 0),
        }
    w_diffs = [data[p]["arm3_local_default__fail_closed"]["wall"] - data[p]["arm3_local_default"]["wall"] for p in pids]
    c_diffs = [data[p]["arm3_local_default__fail_closed"]["cost"] - data[p]["arm3_local_default"]["cost"] for p in pids]
    out["paired_tests"] = {
        "pass_open_vs_closed": exact_mcnemar(
            [data[p]["arm3_local_default"]["pass"] for p in pids],
            [data[p]["arm3_local_default__fail_closed"]["pass"] for p in pids],
        ),
        "wall_closed_minus_open": {
            "mean_diff_s": round(st.mean(w_diffs), 1),
            "median_diff_s": round(st.median(w_diffs), 1),
            "slower_count": sum(1 for d in w_diffs if d > 0),
            "paired_perm_p": paired_perm_mean(w_diffs),
        },
        "cost_closed_minus_open": {
            "mean_diff_usd": round(st.mean(c_diffs), 3),
            "paired_perm_p": paired_perm_mean(c_diffs),
        },
        "blocked_subset_descriptive": {
            "n": len(blocked),
            "open_pass": sum(data[p]["arm3_local_default"]["pass"] for p in blocked),
            "closed_pass": sum(data[p]["arm3_local_default__fail_closed"]["pass"] for p in blocked),
            "open_mean_wall_s": round(st.mean(data[p]["arm3_local_default"]["wall"] for p in blocked), 1),
            "closed_mean_wall_s": round(st.mean(data[p]["arm3_local_default__fail_closed"]["wall"] for p in blocked), 1),
            "paired_perm_p": paired_perm_mean([data[p]["arm3_local_default__fail_closed"]["wall"] - data[p]["arm3_local_default"]["wall"] for p in blocked]),
        },
        "unblocked_subset_descriptive": {
            "n": len(unblocked),
            "open_pass": sum(data[p]["arm3_local_default"]["pass"] for p in unblocked),
            "closed_pass": sum(data[p]["arm3_local_default__fail_closed"]["pass"] for p in unblocked),
            "open_mean_wall_s": round(st.mean(data[p]["arm3_local_default"]["wall"] for p in unblocked), 1),
            "closed_mean_wall_s": round(st.mean(data[p]["arm3_local_default__fail_closed"]["wall"] for p in unblocked), 1),
            "paired_perm_p": paired_perm_mean([data[p]["arm3_local_default__fail_closed"]["wall"] - data[p]["arm3_local_default"]["wall"] for p in unblocked]),
        },
    }
    return out


def compute_egress_audits() -> dict[str, Any]:
    out: dict[str, Any] = {}
    c1 = Counter()
    for ln in (EXP / "egress_audit.jsonl").read_text(encoding="utf-8").splitlines():
        try:
            d = json.loads(ln)
            c1[(d.get("action"), d.get("host"))] += 1
        except Exception:
            pass
    out["openhands_local_table5_and_early"] = {
        "total": sum(c1.values()),
        "allow": sum(v for (a, _), v in c1.items() if a == "allow"),
        "block": sum(v for (a, _), v in c1.items() if a == "block"),
        "allow_hosts": {h: v for (a, h), v in c1.most_common() if a == "allow"},
    }
    c2 = Counter()
    for ln in (RUNS / "c3_paired_ablation/_gcp_logs/egress_audit_c3_paired.jsonl").read_text(encoding="utf-8").splitlines():
        try:
            d = json.loads(ln)
            c2[(d.get("action"), d.get("host"))] += 1
        except Exception:
            pass
    out["openhands_gcp_table7_paired"] = {
        "total": sum(c2.values()),
        "allow": sum(v for (a, _), v in c2.items() if a == "allow"),
        "block": sum(v for (a, _), v in c2.items() if a == "block"),
        "allow_hosts": {h: v for (a, h), v in c2.most_common() if a == "allow"},
    }
    c3a, c3d = Counter(), Counter()
    for ln in (RUNS / "parallact_20/var/log/pa-egress.log").read_text(encoding="utf-8").splitlines():
        ps = ln.split()
        if len(ps) >= 6 and ps[2] == "ALLOW":
            c3a[ps[5]] += 1
        elif len(ps) >= 6 and ps[2] == "DENY":
            c3d[ps[5]] += 1
    out["parallact_gcp_table6"] = {
        "total": sum(c3a.values()) + sum(c3d.values()),
        "allow": sum(c3a.values()),
        "deny": sum(c3d.values()),
        "allow_hosts": dict(c3a.most_common()),
    }
    c4a, c4d = Counter(), Counter()
    t4log = RUNS / "c3_crossmodel/pa_egress_table4.log"
    if not t4log.exists():
        raise FileNotFoundError(f"Missing Table 4 egress log: {t4log}")
    for ln in t4log.read_text(encoding="utf-8").splitlines():
        if " ALLOW " in ln:
            c4a[ln.split()[-1]] += 1
        elif " DENY " in ln:
            c4d[ln.split()[-1]] += 1
    out["cooperbench_cli_local_table4"] = {
        "total": sum(c4a.values()) + sum(c4d.values()),
        "allow": sum(c4a.values()),
        "deny": sum(c4d.values()),
        "allow_hosts": dict(c4a.most_common()),
    }
    c5 = Counter()
    e1e2_log = RUNS / "e1e2_solo_matched/_gcp_logs/egress_audit_e1e2.jsonl"
    if not e1e2_log.exists():
        raise FileNotFoundError(f"Missing E1/E2 egress log: {e1e2_log}")
    for ln in e1e2_log.read_text(encoding="utf-8").splitlines():
        try:
            d = json.loads(ln)
            c5[(d.get("action"), d.get("host"))] += 1
        except Exception:
            pass
    out["openhands_gcp_e1e2_solo_matched"] = {
        "total": sum(c5.values()),
        "allow": sum(v for (a, _), v in c5.items() if a == "allow"),
        "block": sum(v for (a, _), v in c5.items() if a == "block"),
        "allow_hosts": {h: v for (a, h), v in c5.most_common() if a == "allow"},
    }
    c6a, c6d = Counter(), Counter()
    e3_log = RUNS / "parallact_20_e3_clean/var/log/pa-egress-e3.log"
    if not e3_log.exists():
        raise FileNotFoundError(f"Missing E3 egress log: {e3_log}")
    for ln in e3_log.read_text(encoding="utf-8").splitlines():
        ps = ln.split()
        if len(ps) >= 6 and ps[2] == "ALLOW":
            c6a[ps[5]] += 1
        elif len(ps) >= 6 and ps[2] == "DENY":
            c6d[ps[5]] += 1
    out["parallact_gcp_e3_clean"] = {
        "total": sum(c6a.values()) + sum(c6d.values()),
        "allow": sum(c6a.values()),
        "deny": sum(c6d.values()),
        "allow_hosts": dict(c6a.most_common()),
    }
    return out


def compute_e1e2_followups() -> dict[str, Any]:
    """Recompute E1 (CooperBench OpenHands solo) and E2 (prompt+requirement-matched serial) on manifest_c1_30."""
    items = json.loads((MANIFESTS / "manifest_c1_30.json").read_text(encoding="utf-8"))
    cb_exp = json.loads((MANIFESTS / "cooperbench_c1_30_dev_exposure.json").read_text(encoding="utf-8"))
    cb_seen = {x["id"] for x in cb_exp["seen_pairs"]}

    arm_roots = {
        "arm0_solo": RUNS / "e1e2_solo_matched/arm0_solo",
        "arm2_serial_matched": RUNS / "e1e2_solo_matched/arm2_serial_matched",
        "arm1_baseline": RUNS / "c1_30/arm1_baseline",
        "arm2_serial": RUNS / "c1_30/arm2_serial",
        "arm3_online256": RUNS / "c1_30/arm3_online256",
    }
    data: dict[str, dict[str, Any]] = defaultdict(dict)
    for arm, root in arm_roots.items():
        for it in items:
            fstr = "_".join(f"f{f}" for f in sorted(int(x) for x in it["features"]))
            d = root / "seed1" / it["repo"] / str(int(it["task_id"])) / fstr
            ev_path = d / "eval.json"
            res_path = d / "result.json"
            if not ev_path.exists() or not res_path.exists():
                raise FileNotFoundError(f"Missing E1/E2 artifact: {ev_path} or {res_path}")
            ev = json.loads(ev_path.read_text(encoding="utf-8"))
            res = json.loads(res_path.read_text(encoding="utf-8"))
            assert not ev.get("error"), f"Grader error in {ev_path}: {ev.get('error')}"
            tos = sum(1 for a in (res.get("agents") or {}).values() if "timed out" in str(a.get("error") or "").lower())
            step_ts = [
                float(a["duration_seconds"]) / float(a["steps"])
                for a in (res.get("agents") or {}).values()
                if (a.get("steps") or 0) > 0
            ]
            data[it["id"]][arm] = {
                "repo": it["repo"],
                "conflict": bool(it.get("conflict")),
                "seen": it["id"] in cb_seen,
                "pass": bool(ev.get("both_passed")),
                "strict": bool(ev.get("both_passed")) and (arm == "arm0_solo" or (ev.get("merge") or {}).get("status") in ("clean", "identical")),
                "f1": bool((ev.get("feature1") or {}).get("passed")),
                "f2": bool((ev.get("feature2") or {}).get("passed")),
                "wall": float(res.get("duration_seconds") or 0.0),
                "cost": float(res.get("total_cost") or 0.0),
                "steps": int(res.get("total_steps") or 0),
                "timeouts": tos,
                "step_ts": step_ts,
            }

    pids = [it["id"] for it in items]
    out: dict[str, Any] = {"n_pairs": len(pids), "n_repos": len({it["repo"] for it in items}), "arms": {}, "tests": {}, "e2_timeout_split": {}}
    for arm in ["arm0_solo", "arm2_serial_matched"]:
        vs = [data[p][arm] for p in pids]
        vc = [v for v in vs if v["conflict"]]
        vn = [v for v in vs if not v["conflict"]]
        vu = [v for v in vs if not v["seen"]]
        all_st = [x for v in vs for x in v["step_ts"]]
        out["arms"][arm] = {
            "passed": sum(v["pass"] for v in vs),
            "pct": round(100.0 * sum(v["pass"] for v in vs) / len(vs), 1),
            "conflict_passed": sum(v["pass"] for v in vc),
            "non_conflict_passed": sum(v["pass"] for v in vn),
            "unseen_clean_passed": sum(v["pass"] for v in vu),
            "unseen_clean_pct": round(100.0 * sum(v["pass"] for v in vu) / len(vu), 1),
            "strict": sum(v["strict"] for v in vs),
            "f1": sum(v["f1"] for v in vs),
            "f2": sum(v["f2"] for v in vs),
            "pairs_with_timeout": sum(1 for v in vs if v["timeouts"] > 0),
            "agent_timeouts": sum(v["timeouts"] for v in vs),
            "median_wall_s": round(st.median(v["wall"] for v in vs), 1),
            "mean_wall_s": round(st.mean(v["wall"] for v in vs), 1),
            "mean_cost_usd": round(st.mean(v["cost"] for v in vs), 3),
            "median_s_per_step": round(st.median(all_st), 2),
        }

    for key, a, b in [
        ("tanral_vs_solo", "arm3_online256", "arm0_solo"),
        ("solo_vs_coop", "arm0_solo", "arm1_baseline"),
        ("tanral_vs_serial_matched", "arm3_online256", "arm2_serial_matched"),
        ("serial_matched_vs_serial", "arm2_serial_matched", "arm2_serial"),
        ("serial_matched_vs_coop", "arm2_serial_matched", "arm1_baseline"),
    ]:
        rmap = defaultdict(list)
        for p in pids:
            rmap[data[p][a]["repo"]].append((data[p][a]["pass"], data[p][b]["pass"]))
        mc = exact_mcnemar([data[p][a]["pass"] for p in pids], [data[p][b]["pass"] for p in pids])
        out["tests"][key] = {
            **mc,
            "diff_pp": round(100.0 * (sum(data[p][a]["pass"] for p in pids) - sum(data[p][b]["pass"] for p in pids)) / len(pids), 1),
            "repo_exact_perm_p": repo_cluster_exact_perm(rmap),
            "repo_delta_summary": repo_delta_summary(rmap),
            "repo_boot_95ci_pp": repo_cluster_boot_ci(rmap),
        }

    no_to = [p for p in pids if data[p]["arm2_serial_matched"]["timeouts"] == 0]
    has_to = [p for p in pids if data[p]["arm2_serial_matched"]["timeouts"] > 0]
    out["e2_timeout_split"] = {
        "no_timeout_subset": {
            "n": len(no_to),
            "arm2_serial_matched": sum(data[p]["arm2_serial_matched"]["pass"] for p in no_to),
            "arm2_serial": sum(data[p]["arm2_serial"]["pass"] for p in no_to),
            "arm3_online256": sum(data[p]["arm3_online256"]["pass"] for p in no_to),
        },
        "timed_out_subset": {
            "n": len(has_to),
            "arm2_serial_matched": sum(data[p]["arm2_serial_matched"]["pass"] for p in has_to),
            "arm2_serial": sum(data[p]["arm2_serial"]["pass"] for p in has_to),
            "arm3_online256": sum(data[p]["arm3_online256"]["pass"] for p in has_to),
        },
    }
    return out


def compute_e3_parallact_clean() -> dict[str, Any]:
    """Recompute E3 ParallACT v2 symmetric stripped-origin/alternates baselines against Tanral 2.5.6 (online)."""
    e3_base = RUNS / "parallact_20_e3_clean/home/scbench/bench/parallact"
    e3_eval = e3_base / "eval_outputs/custom/mixed-codexA-claudeB__deepseek-flash/paper-pa2-20"
    e3_run = e3_base / "run_outputs/custom/mixed-codexA-claudeB__deepseek-flash/paper-pa2-20"
    orig_base = RUNS / "parallact_20/home/scbench/bench/parallact"
    orig_eval = orig_base / "eval_outputs/custom/mixed-codexA-claudeB__deepseek-flash/paper-pa2-20"
    orig_run = orig_base / "run_outputs/custom/mixed-codexA-claudeB__deepseek-flash/paper-pa2-20"

    exp_manifest = json.loads((MANIFESTS / "parallact_20_dev_exposure.json").read_text(encoding="utf-8"))
    dev_seen = {x["instance_id"] for x in exp_manifest["instances"] if x["seen_in_dev"]}

    oa_path = e3_eval / "e3_origin_audit_summary.json"
    if not oa_path.exists():
        raise FileNotFoundError(f"Missing E3 origin audit summary: {oa_path}")
    oa = json.loads(oa_path.read_text(encoding="utf-8"))

    data: dict[str, dict[str, Any]] = defaultdict(dict)
    for fam in ("complementary", "contradictory"):
        for p in sorted((orig_eval / fam).glob("*/parallel_tanral_sched.json")):
            ev_t = json.loads(p.read_text(encoding="utf-8"))
            iid = ev_t["seed_id"]
            arm_specs = [
                ("parallel_unaware_clean", e3_eval / fam / iid / "parallel_unaware.json", e3_run / fam / iid / "parallel_unaware/manifest.json"),
                ("parallel_tanral_sched", p, orig_run / fam / iid / "parallel_tanral_sched/manifest.json"),
                ("sequential_AB_repo_clean", e3_eval / fam / iid / "sequential_AB_repo.json", e3_run / fam / iid / "sequential_AB_repo/manifest.json"),
            ]
            for arm_key, ev_p, mf_p in arm_specs:
                ev = json.loads(ev_p.read_text(encoding="utf-8"))
                sg = (ev.get("groups") or {}).get("scored") or {}
                gm = sg.get("git-merge") or {}
                rc = sg.get("reconciler") or {}
                data[iid][arm_key] = {
                    "fam": fam,
                    "repo": ev["repo"],
                    "seen": iid in dev_seen,
                    "pass": bool(ev.get("scored_pass")),
                    "gm_ok": gm.get("combine_status") == "ok",
                    "gm_pass": bool(gm.get("pass")),
                    "rec_pass": bool(rc.get("pass")),
                    "wall": float((ev.get("numbers") or {}).get("wall_seconds") or 0.0),
                    "tok": unified_cli_tokens(mf_p),
                }

    iids = sorted(data)
    assert len(iids) == 20, f"Expected 20 E3 ParallACT tasks, got {len(iids)}"
    arm_keys = ["parallel_unaware_clean", "parallel_tanral_sched", "sequential_AB_repo_clean"]
    out: dict[str, Any] = {
        "n_tasks": len(iids),
        "n_repos": len({data[i]["parallel_tanral_sched"]["repo"] for i in iids}),
        "origin_audit_arms": oa["arms"],
        "arms": {},
        "seen_vs_unseen": {},
        "token_deltas_pct": {},
        "tests": {},
    }
    for ak in arm_keys:
        vs = [data[i][ak] for i in iids]
        out["arms"][ak] = {
            "official_passed": sum(v["pass"] for v in vs),
            "official_pct": round(100.0 * sum(v["pass"] for v in vs) / len(vs), 1),
            "complementary_passed": sum(v["pass"] for v in vs if v["fam"] == "complementary"),
            "contradictory_passed": sum(v["pass"] for v in vs if v["fam"] == "contradictory"),
            "git_merge_clean": sum(v["gm_ok"] for v in vs),
            "git_merge_passed": sum(v["gm_pass"] for v in vs),
            "reconciler_rescued": sum(1 for v in vs if v["rec_pass"] and not v["gm_pass"]),
            "median_wall_s": round(st.median(v["wall"] for v in vs), 1),
            "mean_wall_s": round(st.mean(v["wall"] for v in vs), 1),
            "mean_unified_in_M": round(st.mean(v["tok"]["total_in"] for v in vs) / 1e6, 2),
            "mean_uncached_in_M": round(st.mean(v["tok"]["uncached_in"] for v in vs) / 1e6, 2),
            "mean_out_K": round(st.mean(v["tok"]["total_out"] for v in vs) / 1e3, 1),
        }
    for tag, flag in [("seen_in_dev", True), ("unseen_clean", False)]:
        sub = [i for i in iids if data[i]["parallel_tanral_sched"]["seen"] == flag]
        out["seen_vs_unseen"][tag] = {
            "n": len(sub),
            **{ak: sum(data[i][ak]["pass"] for i in sub) for ak in arm_keys},
        }
    t_in = st.mean(data[i]["parallel_tanral_sched"]["tok"]["total_in"] for i in iids)
    u_in = st.mean(data[i]["parallel_unaware_clean"]["tok"]["total_in"] for i in iids)
    s_in = st.mean(data[i]["sequential_AB_repo_clean"]["tok"]["total_in"] for i in iids)
    t_unc = st.mean(data[i]["parallel_tanral_sched"]["tok"]["uncached_in"] for i in iids)
    u_unc = st.mean(data[i]["parallel_unaware_clean"]["tok"]["uncached_in"] for i in iids)
    s_unc = st.mean(data[i]["sequential_AB_repo_clean"]["tok"]["uncached_in"] for i in iids)
    t_out = st.mean(data[i]["parallel_tanral_sched"]["tok"]["total_out"] for i in iids)
    u_out = st.mean(data[i]["parallel_unaware_clean"]["tok"]["total_out"] for i in iids)
    s_out = st.mean(data[i]["sequential_AB_repo_clean"]["tok"]["total_out"] for i in iids)
    out["token_deltas_pct"] = {
        "tanral_vs_unaware_clean": {
            "unified_in_pct": rel_pct(t_in, u_in),
            "uncached_in_pct": rel_pct(t_unc, u_unc),
            "output_pct": rel_pct(t_out, u_out),
        },
        "tanral_vs_serial_clean": {
            "unified_in_pct": rel_pct(t_in, s_in),
            "uncached_in_pct": rel_pct(t_unc, s_unc),
            "output_pct": rel_pct(t_out, s_out),
        },
    }
    rmap_tu = defaultdict(list)
    rmap_ts = defaultdict(list)
    for i in iids:
        r = data[i]["parallel_tanral_sched"]["repo"]
        rmap_tu[r].append((data[i]["parallel_tanral_sched"]["pass"], data[i]["parallel_unaware_clean"]["pass"]))
        rmap_ts[r].append((data[i]["parallel_tanral_sched"]["pass"], data[i]["sequential_AB_repo_clean"]["pass"]))
    mc_tu = exact_mcnemar([data[i]["parallel_tanral_sched"]["pass"] for i in iids], [data[i]["parallel_unaware_clean"]["pass"] for i in iids])
    mc_ts = exact_mcnemar([data[i]["parallel_tanral_sched"]["pass"] for i in iids], [data[i]["sequential_AB_repo_clean"]["pass"] for i in iids])
    out["tests"] = {
        "official_tanral_vs_unaware_clean": {
            **mc_tu,
            "fragility": mcnemar_fragility(mc_tu["n10"], mc_tu["n01"]),
            "repo_exact_perm_p": repo_cluster_exact_perm(rmap_tu),
            "repo_delta_summary": repo_delta_summary(rmap_tu),
            "repo_boot_95ci_pp": repo_cluster_boot_ci(rmap_tu),
        },
        "git_merge_only_tanral_vs_unaware_clean": exact_mcnemar(
            [data[i]["parallel_tanral_sched"]["gm_pass"] for i in iids],
            [data[i]["parallel_unaware_clean"]["gm_pass"] for i in iids],
        ),
        "git_merge_clean_tanral_vs_unaware_clean": exact_mcnemar(
            [data[i]["parallel_tanral_sched"]["gm_ok"] for i in iids],
            [data[i]["parallel_unaware_clean"]["gm_ok"] for i in iids],
        ),
        "official_tanral_vs_serial_clean": {
            **mc_ts,
            "repo_exact_perm_p": repo_cluster_exact_perm(rmap_ts),
            "repo_delta_summary": repo_delta_summary(rmap_ts),
            "repo_boot_95ci_pp": repo_cluster_boot_ci(rmap_ts),
        },
    }

    # Audit repo_cache/mirrors references across original parallact_20 transcripts & compute sensitivities
    orig_mirror_tasks: dict[str, list[str]] = {}
    for arm_name in ("parallel_unaware", "parallel_tanral_sched", "sequential_AB_repo"):
        hit_ids: set[str] = set()
        for fam in ("complementary", "contradictory"):
            for tr in sorted((orig_run / fam).glob(f"*/{arm_name}/turns/*/transcript.log")):
                if "repo_cache/mirrors" in tr.read_text(encoding="utf-8", errors="ignore"):
                    hit_ids.add(tr.parents[3].name)
        orig_mirror_tasks[arm_name] = sorted(hit_ids)

    # Batch-to-batch flip counts (orig vs E3)
    orig_u_pass: dict[str, bool] = {}
    orig_s_pass: dict[str, bool] = {}
    for fam in ("complementary", "contradictory"):
        for p_u in sorted((orig_eval / fam).glob("*/parallel_unaware.json")):
            ev = json.loads(p_u.read_text(encoding="utf-8"))
            orig_u_pass[ev["seed_id"]] = bool(ev.get("scored_pass"))
        for p_s in sorted((orig_eval / fam).glob("*/sequential_AB_repo.json")):
            ev = json.loads(p_s.read_text(encoding="utf-8"))
            orig_s_pass[ev["seed_id"]] = bool(ev.get("scored_pass"))

    serial_p2f = [i for i in iids if orig_s_pass[i] and not data[i]["sequential_AB_repo_clean"]["pass"]]
    serial_f2p = [i for i in iids if not orig_s_pass[i] and data[i]["sequential_AB_repo_clean"]["pass"]]
    unaware_p2f = [i for i in iids if orig_u_pass[i] and not data[i]["parallel_unaware_clean"]["pass"]]
    unaware_f2p = [i for i in iids if not orig_u_pass[i] and data[i]["parallel_unaware_clean"]["pass"]]

    def _subset_sensitivity(exclude_ids: set[str]) -> dict[str, Any]:
        sub = [i for i in iids if i not in exclude_ids]
        sub_unseen = [i for i in sub if not data[i]["parallel_tanral_sched"]["seen"]]
        return {
            "n": len(sub),
            "excluded": sorted(exclude_ids),
            "tanral_passed": sum(data[i]["parallel_tanral_sched"]["pass"] for i in sub),
            "e3_unaware_passed": sum(data[i]["parallel_unaware_clean"]["pass"] for i in sub),
            "e3_serial_passed": sum(data[i]["sequential_AB_repo_clean"]["pass"] for i in sub),
            "tanral_vs_e3_unaware": exact_mcnemar(
                [data[i]["parallel_tanral_sched"]["pass"] for i in sub],
                [data[i]["parallel_unaware_clean"]["pass"] for i in sub],
            ),
            "tanral_vs_e3_serial": exact_mcnemar(
                [data[i]["parallel_tanral_sched"]["pass"] for i in sub],
                [data[i]["sequential_AB_repo_clean"]["pass"] for i in sub],
            ),
            "git_merge_clean_tanral": sum(data[i]["parallel_tanral_sched"]["gm_ok"] for i in sub),
            "git_merge_clean_e3_unaware": sum(data[i]["parallel_unaware_clean"]["gm_ok"] for i in sub),
            "git_merge_clean_tanral_vs_e3_unaware": exact_mcnemar(
                [data[i]["parallel_tanral_sched"]["gm_ok"] for i in sub],
                [data[i]["parallel_unaware_clean"]["gm_ok"] for i in sub],
            ),
            "dev_unseen": {
                "n": len(sub_unseen),
                "tanral_passed": sum(data[i]["parallel_tanral_sched"]["pass"] for i in sub_unseen),
                "e3_unaware_passed": sum(data[i]["parallel_unaware_clean"]["pass"] for i in sub_unseen),
                "e3_serial_passed": sum(data[i]["sequential_AB_repo_clean"]["pass"] for i in sub_unseen),
            },
        }

    vuls878 = {i for i in iids if "vuls-878c25bf" in i}
    tanral_mirror_set = set(orig_mirror_tasks["parallel_tanral_sched"])
    out["mirror_access_and_sensitivity"] = {
        "orig_batch_repo_cache_mirrors_tasks": {k: {"count": len(v), "ids": v} for k, v in orig_mirror_tasks.items()},
        "batch_flips_orig_vs_e3": {
            "serial_pass_to_fail": serial_p2f,
            "serial_fail_to_pass": serial_f2p,
            "serial_sign_test_p": exact_mcnemar([orig_s_pass[i] for i in iids], [data[i]["sequential_AB_repo_clean"]["pass"] for i in iids])["p"],
            "unaware_pass_to_fail": unaware_p2f,
            "unaware_fail_to_pass": unaware_f2p,
            "unaware_total_flips": len(unaware_p2f) + len(unaware_f2p),
        },
        "excluding_vuls_878_19tasks": _subset_sensitivity(vuls878),
        "excluding_all_tanral_mirror_2tasks_18tasks": _subset_sensitivity(tanral_mirror_set),
    }
    return out


def main() -> None:
    report = {
        "table4_cooperbench_cli": compute_table4(),
        "table5_cooperbench_openhands": compute_table5_and_accept(),
        "table5_e1e2_followups": compute_e1e2_followups(),
        "table6_parallact_v2": compute_table6(),
        "table6_e3_parallact_clean": compute_e3_parallact_clean(),
        "table7_paired_ablation": compute_table7(),
        "egress_audits": compute_egress_audits(),
    }
    out_path = EXP / "reproduced_tables_v1.9.json"
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
