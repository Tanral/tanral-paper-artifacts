#!/usr/bin/env python3
"""Authoritative, self-contained Phase 2 / 2.1 offline analysis & audit script (Route A: JSS / IST / ASE).

Recomputes every metric across all Phase 2 & Phase 2.1 suites strictly from raw local artifacts:
  - Stage 1 (P0-1 + P1-1): CooperBench-OpenHands 6-arm symmetric causal matrix (N=30, 180 runs)
  - Stage 2a (P1-2a): Real transatlantic GCP WAN (us-east1-b <-> europe-west4-a, 8 conflict pairs + RTT probes)
  - Stage 2b (P1-2b): Real end-to-end SIGKILL lease-expiry crash-takeover (5 conflict pairs, lease=15s)
  - Stage 3 (P0-2): ParallACT v2 Docker-isolated, full-history 3-arm clean rerun (N=20, 60 runs + official eval.grade)
  - Stage 4a (v2.1): 2x2 handoff factorial extension (arm3_local_no_handoff + arm2_serial_with_summary, N=30, 60 runs)
  - Stage 4b (v2.1): Real N=3 three-agent live LLM CooperBench pilot (coop_n3 vs tanral_n3, 5 tasks, 10 runs)
  - Stage 4c (v2.1): Server SIGKILL+WAL durability (N=10), N=3 protocol chain/crash (N=20), security isolation (5/5)

Writes verified JSON report to `experiments/phase2_results_summary.json` and prints a concise tables summary.
"""
from __future__ import annotations

import itertools
import json
import math
import random
import re
import statistics as st
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

EXP = Path(__file__).resolve().parent
RUNS = EXP / "runs"
MANIFESTS = EXP / "manifests"


def parse_ts(s: str) -> float:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def roc_auc_with_boot_ci(pos: list[float], neg: list[float], B: int = 10000, seed: int = 42) -> dict[str, Any]:
    """Exact Mann-Whitney ROC AUC with stratified bootstrap 95% CI."""
    def _auc(ps: list[float], ns: list[float]) -> float:
        if not ps or not ns:
            return 0.5
        wins = 0.0
        for p in ps:
            for n in ns:
                if p > n:
                    wins += 1.0
                elif p == n:
                    wins += 0.5
        return wins / (len(ps) * len(ns))

    obs = _auc(pos, neg)
    rng = random.Random(seed)
    boots = sorted(_auc([rng.choice(pos) for _ in pos], [rng.choice(neg) for _ in neg]) for _ in range(B))
    return {
        "auc": round(obs, 4),
        "boot_95ci": [round(boots[int(0.025 * B)], 3), round(boots[int(0.975 * B)], 3)],
        "n_pos": len(pos),
        "n_neg": len(neg),
    }


_BASE_SHA_CACHE: dict[str, str] = {}


def parse_base_sha(it: dict[str, Any], s1_root: Path) -> str:
    pid = it["id"]
    if pid in _BASE_SHA_CACHE:
        return _BASE_SHA_CACHE[pid]
    fstr = "_".join(f"f{f}" for f in sorted(int(x) for x in it["features"]))
    for arm in ("arm1_baseline", "arm3_local_default", "arm_bare_mutex", "arm2_serial_matched"):
        p = s1_root / arm / "seed1" / it["repo"] / str(int(it["task_id"])) / fstr / "eval.json"
        if p.exists():
            m = re.search(r"HEAD is now at ([0-9a-f]{7,})", p.read_text(errors="ignore"))
            if m:
                _BASE_SHA_CACHE[pid] = m.group(1)
                return m.group(1)
    return ""


def inspect_traj_truncation_and_actions(d: Path, res: dict[str, Any]) -> tuple[int, int, int]:
    """Return (wall_timeouts, iter_cap_stops, total_action_events) across agents in a run dir.

    OpenHands logs max_iterations=100 exhaustion as a ConversationErrorEvent inside the
    trajectory JSON while result.json still reports status='Submitted' and error=None.
    """
    wall_to = iter_cap = actions = 0
    for key, ag in (res.get("agents") or {}).items():
        tj_name = "solo_traj.json" if key == "solo" else f"agent{ag.get('feature_id')}_traj.json"
        tj_path = d / tj_name
        msgs: list[dict[str, Any]] = []
        if tj_path.exists():
            try:
                msgs = json.loads(tj_path.read_text()).get("messages") or []
            except Exception:
                msgs = []
        actions += sum(1 for m in msgs if m.get("event_type") == "ActionEvent")
        if "timed out" in str(ag.get("error") or "").lower():
            wall_to += 1
        elif any(m.get("event_type") == "ConversationErrorEvent" for m in msgs[-3:]):
            iter_cap += 1
    return wall_to, iter_cap, actions


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> list[float]:
    if n == 0:
        return [0.0, 0.0]
    p = k / n
    d = 1.0 + z * z / n
    c = (p + z * z / (2.0 * n)) / d
    h = z * math.sqrt((p * (1.0 - p) / n) + (z * z / (4.0 * n * n))) / d
    return [round(100.0 * max(0.0, c - h), 1), round(100.0 * min(1.0, c + h), 1)]


def exact_mcnemar(a: list[bool], b: list[bool]) -> dict[str, Any]:
    n11 = sum(1 for x, y in zip(a, b) if x and y)
    n10 = sum(1 for x, y in zip(a, b) if x and not y)
    n01 = sum(1 for x, y in zip(a, b) if not x and y)
    n00 = sum(1 for x, y in zip(a, b) if not x and not y)
    n = n10 + n01
    p = 1.0 if n == 0 else min(1.0, 2.0 * sum(math.comb(n, i) for i in range(min(n10, n01) + 1)) / (2 ** n))
    return {"n11": n11, "n10": n10, "n01": n01, "n00": n00, "p": round(p, 4)}


def mcnemar_fragility(n10: int, n01: int, alpha: float = 0.05) -> dict[str, Any]:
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


def exact_wilcoxon_signed_rank(diffs: list[float]) -> float:
    """Exact two-sided Wilcoxon signed-rank p-value via integer DP over doubled average ranks."""
    nz = [x for x in diffs if abs(x) > 1e-12]
    if not nz:
        return 1.0
    abs_sorted = sorted(abs(x) for x in nz)
    r2: list[int] = []
    for x in nz:
        ax = abs(x)
        idxs = [j for j, v in enumerate(abs_sorted) if v == ax]
        r2.append(idxs[0] + idxs[-1] + 2)  # exact 2 * average_rank (always an integer)
    w_obs = sum(r for r, x in zip(r2, nz) if x > 0)
    mid = sum(r2) / 2.0
    dist_obs = abs(w_obs - mid)
    dist: Counter[int] = Counter({0: 1})
    for r in r2:
        nd: Counter[int] = Counter()
        for s_val, cnt in dist.items():
            nd[s_val] += cnt
            nd[s_val + r] += cnt
        dist = nd
    hit = sum(cnt for s_val, cnt in dist.items() if abs(s_val - mid) >= dist_obs - 1e-9)
    return round(hit / (2 ** len(r2)), 4)


def rel_pct(a: float, b: float) -> float:
    return round(100.0 * (a - b) / b, 1)


def sum_oh_tokens(res: dict[str, Any]) -> dict[str, int]:
    """Sum input / cache_read / output tokens across OpenHands agents in result.json."""
    inp = cr = out = 0
    for a in (res.get("agents") or {}).values():
        tok = a.get("tokens") or {}
        if tok:
            inp += int(tok.get("input_tokens") or tok.get("prompt_tokens") or 0)
            cr += int(tok.get("cache_read_tokens") or tok.get("cached_tokens") or 0)
            out += int(tok.get("output_tokens") or tok.get("completion_tokens") or 0)
        else:
            inp += int(a.get("input_tokens") or 0)
            cr += int(a.get("cache_read_tokens") or 0)
            out += int(a.get("output_tokens") or 0)
    return {"input": inp, "cache_read": cr, "output": out}


def unified_cli_tokens(manifest_path: Path) -> dict[str, int]:
    """Unified token accounting for Codex CLI (A) + Claude Code (B).
    Codex `input_tokens` ALREADY includes `cache_read_tokens`; Claude Code does NOT.
    """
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


def analyze_stage1() -> dict[str, Any]:
    root = RUNS / "phase2_c1_deepseek30"
    manifest = json.loads((MANIFESTS / "manifest_c1_30.json").read_text())
    cb_exp = json.loads((MANIFESTS / "cooperbench_c1_30_dev_exposure.json").read_text())
    cb_seen = {x["id"] for x in cb_exp["seen_pairs"]}
    assert len(manifest) == 30

    arms = [
        "arm1_baseline",
        "arm_bare_mutex",
        "arm3_local_path_only",
        "arm3_local_default",
        "arm2_serial_matched",
        "arm0_solo_2x",
    ]
    data: dict[str, dict[str, Any]] = defaultdict(dict)
    clean_git_all_count = 0

    for arm in arms:
        for it in manifest:
            fstr = "_".join(f"f{f}" for f in sorted(int(x) for x in it["features"]))
            d = root / arm / "seed1" / it["repo"] / str(int(it["task_id"])) / fstr
            res = json.loads((d / "result.json").read_text())
            ev = json.loads((d / "eval.json").read_text())
            om_p = d / "eval_origin_main.json"
            om = json.loads(om_p.read_text()) if om_p.exists() else None
            if res.get("clean_git_all"):
                clean_git_all_count += 1

            native_pass = bool(ev.get("both_passed"))
            fair_ev = om if (arm == "arm_bare_mutex" and om is not None) else ev
            fair_pass = bool(fair_ev.get("both_passed"))
            f1_pass = bool((fair_ev.get("feature1") or {}).get("passed"))
            f2_pass = bool((fair_ev.get("feature2") or {}).get("passed"))
            merge_st = (ev.get("merge") or {}).get("status")
            fair_merge_st = (fair_ev.get("merge") or {}).get("status")
            strict = native_pass and (merge_st in ("clean", "identical") or arm in ("arm0_solo_2x", "arm2_serial_matched"))
            fair_strict = fair_pass and (fair_merge_st in ("clean", "identical") or arm in ("arm0_solo_2x", "arm2_serial_matched"))

            # Tokens: check agent*_traj.json if result.json doesn't store token breakdown
            tok = sum_oh_tokens(res)
            if tok["input"] == 0 and tok["output"] == 0:
                for tj in sorted(d.glob("agent*_traj.json")):
                    tjd = json.loads(tj.read_text())
                    u = tjd.get("usage") or tjd.get("metrics") or {}
                    tok["input"] += int(u.get("input_tokens") or u.get("prompt_tokens") or 0)
                    tok["cache_read"] += int(u.get("cache_read_tokens") or 0)
                    tok["output"] += int(u.get("output_tokens") or u.get("completion_tokens") or 0)

            wall_to, iter_cap, action_events = inspect_traj_truncation_and_actions(d, res)
            timeouts = wall_to
            base_sha = parse_base_sha(it, root)
            heads = [str(ag.get("head_commit") or "") for ag in (res.get("agents") or {}).values()]
            both_at_base = bool(base_sha) and bool(heads) and all(h.startswith(base_sha) for h in heads)
            head_ident_raw = bool(res.get("head_identical"))
            head_commit_conv = None if arm in ("arm0_solo_2x", "arm2_serial_matched") else (head_ident_raw and not both_at_base)
            strict_deliv_conv = None if arm in ("arm0_solo_2x", "arm2_serial_matched") else (
                head_ident_raw and not both_at_base and bool(res.get("tree_identical")) and bool(res.get("patch_identical"))
            )
            snap_p = d / "tanral_snapshot.json"
            telem: dict[str, Any] = {}
            if snap_p.exists():
                snap = json.loads(snap_p.read_text())
                evs = sorted(snap.get("events") or [], key=lambda e: parse_ts(e["at"]))
                kinds = [e.get("kind") for e in evs]
                djs = [e.get("detail") or {} for e in evs if e.get("kind") == "decision_judged"]
                wait_share = None
                non_wait_s = None
                span_s = None
                dones = [e for e in evs if e.get("kind") == "done"]
                if dones:
                    td = parse_ts(dones[0]["at"])
                    ft = dones[0].get("task")
                    ot = "T-2" if ft == "T-1" else "T-1"
                    oevs = [e for e in evs if e.get("task") == ot]
                    if oevs:
                        t0 = parse_ts(oevs[0]["at"])
                        if td > t0:
                            ws = 0.0
                            opened = None
                            for e in oevs:
                                k = e.get("kind")
                                ts = parse_ts(e["at"])
                                if k in ("start_wait", "wait_need"):
                                    opened = ts
                                elif k in ("start_released", "wait_released") and opened is not None:
                                    ws += max(0.0, min(ts, td) - opened)
                                    opened = None
                            if opened is not None:
                                ws += max(0.0, td - opened)
                            span_s = td - t0
                            wait_share = 100.0 * ws / span_s
                            non_wait_s = max(0.0, span_s - ws)
                ordered_tasks = sorted(
                    snap.get("tasks") or [],
                    key=lambda t: int(str(t.get("id") or "T-0").split("-")[-1]),
                )
                telem = {
                    "start_wait": "start_wait" in kinds,
                    "wait_need": "wait_need" in kinds,
                    "gate_pull_first": "gate_pull_first" in kinds,
                    "gate_pull_first_events": sum(1 for k in kinds if k == "gate_pull_first"),
                    "converged": "converged" in kinds,
                    "decision_judged": djs,
                    "req_texts": sorted(str(t.get("requirement") or "") for t in ordered_tasks),
                    "req_texts_ordered": [str(t.get("requirement") or "") for t in ordered_tasks],
                    "project_name": str((snap.get("project") or {}).get("name") or ""),
                    "wait_share_pct": round(wait_share, 2) if wait_share is not None else None,
                    "non_wait_s": round(non_wait_s, 1) if non_wait_s is not None else None,
                    "span_s": round(span_s, 1) if span_s is not None else None,
                }

            data[it["id"]][arm] = {
                "repo": it["repo"],
                "conflict": bool(it.get("conflict")),
                "seen_in_dev": it["id"] in cb_seen,
                "fair_pass": fair_pass,
                "native_pass": native_pass,
                "f1_pass": f1_pass,
                "f2_pass": f2_pass,
                "strict": strict,
                "fair_strict": fair_strict,
                "head_ident": head_ident_raw,
                "head_both_at_base": both_at_base,
                "head_commit_conv": head_commit_conv,
                "strict_delivery_conv": strict_deliv_conv,
                "tree_ident": bool(res.get("tree_identical")),
                "patch_ident": bool(res.get("patch_identical")),
                "wall": float(res.get("duration_seconds") or 0.0),
                "steps": int(res.get("total_steps") or 0),
                "action_events": action_events,
                "timeouts": timeouts,
                "iter_cap_stops": iter_cap,
                "truncated_agents": wall_to + iter_cap,
                "msgs": int(res.get("messages_sent") or 0),
                "tokens": tok,
                "telem": telem,
            }

    pids = [it["id"] for it in manifest]
    out: dict[str, Any] = {
        "n_pairs": len(pids),
        "n_runs": len(pids) * len(arms),
        "clean_git_all_count": clean_git_all_count,
        "arms": {},
        "seen_vs_unseen": {},
        "decision_engine": {},
        "audits": {},
        "tests": {},
    }

    for arm in arms:
        vs = [data[p][arm] for p in pids]
        vc = [v for v in vs if v["conflict"]]
        vn = [v for v in vs if not v["conflict"]]
        kf = sum(v["fair_pass"] for v in vs)
        kn = sum(v["native_pass"] for v in vs)
        kc = sum(v["fair_pass"] for v in vc)
        knc = sum(v["fair_pass"] for v in vn)
        n_agents = 30 if arm == "arm0_solo_2x" else 60
        row: dict[str, Any] = {
            "fair_passed": kf,
            "fair_pct": round(100.0 * kf / len(vs), 1),
            "fair_wilson_95ci": wilson_ci(kf, len(vs)),
            "native_passed": kn,
            "native_pct": round(100.0 * kn / len(vs), 1),
            "conflict_passed": kc,
            "conflict_pct": round(100.0 * kc / len(vc), 1),
            "non_conflict_passed": knc,
            "non_conflict_pct": round(100.0 * knc / len(vn), 1),
            "f1_passed": sum(v["f1_pass"] for v in vs),
            "f2_passed": sum(v["f2_pass"] for v in vs),
            "strict_passed": sum(v["strict"] for v in vs),
            "fair_strict_passed": sum(v["fair_strict"] for v in vs),
            "head_identical": sum(v["head_ident"] for v in vs),
            "head_both_at_base": sum(v["head_ident"] and v["head_both_at_base"] for v in vs),
            "head_commit_converged": None if arm in ("arm0_solo_2x", "arm2_serial_matched") else sum(bool(v["head_commit_conv"]) for v in vs),
            "strict_delivery_converged": None if arm in ("arm0_solo_2x", "arm2_serial_matched") else sum(bool(v["strict_delivery_conv"]) for v in vs),
            "tree_identical": sum(v["tree_ident"] for v in vs),
            "patch_identical": sum(v["patch_ident"] for v in vs),
            "median_wall_s": round(st.median(v["wall"] for v in vs), 1),
            "mean_wall_s": round(st.mean(v["wall"] for v in vs), 1),
            "conflict_median_wall_s": round(st.median(v["wall"] for v in vc), 1),
            "non_conflict_median_wall_s": round(st.median(v["wall"] for v in vn), 1),
            "median_steps": round(st.median(v["steps"] for v in vs), 1),
            "mean_steps": round(st.mean(v["steps"] for v in vs), 1),
            "median_action_events": round(st.median(v["action_events"] for v in vs), 1),
            "agent_timeouts": sum(v["timeouts"] for v in vs),
            "agent_iter_cap_stops": sum(v["iter_cap_stops"] for v in vs),
            "total_truncated_agents": sum(v["truncated_agents"] for v in vs),
            "total_agents": n_agents,
            "pairs_with_timeout": sum(1 for v in vs if v["timeouts"] > 0),
            "pairs_with_truncated_agent": sum(1 for v in vs if v["truncated_agents"] > 0),
            "total_input_M": round(sum(v["tokens"]["input"] for v in vs) / 1e6, 2),
            "total_cache_read_M": round(sum(v["tokens"]["cache_read"] for v in vs) / 1e6, 2),
            "total_output_M": round(sum(v["tokens"]["output"] for v in vs) / 1e6, 2),
        }
        if arm in ("arm3_local_default", "arm3_local_path_only"):
            ts = [v["telem"] for v in vs]
            ws_vals = [t["wait_share_pct"] for t in ts if t.get("wait_share_pct") is not None]
            nw_vals = [t["non_wait_s"] for t in ts if t.get("non_wait_s") is not None]
            row["tanral_telemetry"] = {
                "start_wait": sum(1 for t in ts if t.get("start_wait")),
                "wait_need": sum(1 for t in ts if t.get("wait_need")),
                "gate_pull_first": sum(1 for t in ts if t.get("gate_pull_first")),
                "gate_pull_first_events": sum(int(t.get("gate_pull_first_events") or 0) for t in ts),
                "converged": sum(1 for t in ts if t.get("converged")),
                "decision_judged_pairs": sum(1 for t in ts if t.get("decision_judged")),
                "wait_share_n": len(ws_vals),
                "median_wait_share_pct": round(st.median(ws_vals), 1) if ws_vals else None,
                "mean_wait_share_pct": round(st.mean(ws_vals), 1) if ws_vals else None,
                "median_non_wait_s": round(st.median(nw_vals), 1) if nw_vals else None,
            }
            # Decision Engine breakdown by conflict vs non-conflict + ROC AUC with bootstrap 95% CI
            de_info: dict[str, Any] = {}
            pos_confs: list[float] = []
            neg_confs: list[float] = []
            for tag, flag in (("conflict_20", True), ("non_conflict_10", False)):
                rels = Counter()
                confs = []
                for v in vs:
                    if v["conflict"] != flag:
                        continue
                    pair_confs = []
                    for dj in v["telem"].get("decision_judged") or []:
                        for r in dj.get("relations") or []:
                            rels[r.get("relation")] += 1
                            if r.get("confidence") is not None:
                                confs.append(float(r["confidence"]))
                                pair_confs.append(float(r["confidence"]))
                    if pair_confs:
                        (pos_confs if flag else neg_confs).append(max(pair_confs))
                de_info[tag] = {
                    "relations": dict(rels),
                    "confidence_median": round(st.median(confs), 3) if confs else None,
                    "confidence_mean": round(st.mean(confs), 3) if confs else None,
                    "confidence_min": round(min(confs), 3) if confs else None,
                    "confidence_max": round(max(confs), 3) if confs else None,
                }
            if pos_confs and neg_confs:
                de_info["roc_auc"] = roc_auc_with_boot_ci(pos_confs, neg_confs)
            out["decision_engine"][arm] = de_info
        out["arms"][arm] = row

    # Bare-mutex & serial_matched operational audits
    sn_releases = sn_pairs = no_om_pairs = 0
    serm_uncomm = serm_uncomm_pass = serm_wip = serm_wip_pass = 0
    for it in manifest:
        f1, f2 = sorted(int(x) for x in it["features"])
        fstr = f"f{f1}_f{f2}"
        dm = root / "arm_bare_mutex/seed1" / it["repo"] / str(int(it["task_id"])) / fstr
        msnap = json.loads((dm / "bare_mutex_snapshot.json").read_text())
        k_sn = sum(1 for e in msnap.get("events") or [] if e.get("kind") == "lock_released" and (e.get("detail") or {}).get("reason") == "safety_net")
        sn_releases += k_sn
        sn_pairs += int(k_sn > 0)
        no_om_pairs += int(not (dm / "eval_origin_main.json").exists())
        ds = root / "arm2_serial_matched/seed1" / it["repo"] / str(int(it["task_id"])) / fstr
        rs = json.loads((ds / "result.json").read_text())
        ev_s = json.loads((ds / "eval.json").read_text())
        if str(rs["agents"]["agent1"].get("head_commit") or "").startswith(parse_base_sha(it, root)):
            serm_uncomm += 1
            serm_uncomm_pass += int(bool(ev_s.get("both_passed")))
        t2_txt = (ds / f"agent{f2}_traj.json").read_text(errors="ignore")
        if "wip: serial handoff" in t2_txt:
            serm_wip += 1
            serm_wip_pass += int(bool(ev_s.get("both_passed")))
    out["audits"] = {
        "bare_mutex_safety_net_releases": sn_releases,
        "bare_mutex_safety_net_pairs": sn_pairs,
        "bare_mutex_no_origin_main_pairs": no_om_pairs,
        "serial_matched_wip_handoff_pairs": serm_wip,
        "serial_matched_wip_handoff_passed": serm_wip_pass,
        "serial_matched_leaders_uncommitted": serm_uncomm,
        "serial_matched_uncommitted_passed_follower_only": serm_uncomm_pass,
    }

    for tag, flag in (("seen_in_dev", True), ("unseen_clean", False)):
        sub = [p for p in pids if data[p]["arm1_baseline"]["seen_in_dev"] == flag]
        out["seen_vs_unseen"][tag] = {
            "n": len(sub),
            **{arm: sum(data[p][arm]["fair_pass"] for p in sub) for arm in arms},
        }

    # Key paired comparisons
    comparisons = [
        ("tanral_vs_coop", "arm3_local_default", "arm1_baseline", "fair_pass"),
        ("tanral_vs_bare_mutex_fair", "arm3_local_default", "arm_bare_mutex", "fair_pass"),
        ("tanral_vs_bare_mutex_native", "arm3_local_default", "arm_bare_mutex", "native_pass"),
        ("tanral_vs_bare_mutex_head_ident", "arm3_local_default", "arm_bare_mutex", "head_ident"),
        ("tanral_vs_bare_mutex_commit_head", "arm3_local_default", "arm_bare_mutex", "head_commit_conv"),
        ("tanral_vs_bare_mutex_strict_delivery", "arm3_local_default", "arm_bare_mutex", "strict_delivery_conv"),
        ("tanral_vs_path_only", "arm3_local_default", "arm3_local_path_only", "fair_pass"),
        ("tanral_vs_serial_matched", "arm3_local_default", "arm2_serial_matched", "fair_pass"),
        ("tanral_vs_solo_2x", "arm3_local_default", "arm0_solo_2x", "fair_pass"),
        ("path_only_vs_bare_mutex_fair", "arm3_local_path_only", "arm_bare_mutex", "fair_pass"),
        ("path_only_vs_bare_mutex_native", "arm3_local_path_only", "arm_bare_mutex", "native_pass"),
        ("bare_mutex_vs_coop_fair", "arm_bare_mutex", "arm1_baseline", "fair_pass"),
    ]
    for name, a, b, field in comparisons:
        rmap = defaultdict(list)
        for p in pids:
            rmap[data[p][a]["repo"]].append((data[p][a][field], data[p][b][field]))
        mc = exact_mcnemar([data[p][a][field] for p in pids], [data[p][b][field] for p in pids])
        out["tests"][name] = {
            **mc,
            "fragility": mcnemar_fragility(mc["n10"], mc["n01"]),
            "repo_exact_perm_p": repo_cluster_exact_perm(rmap),
            "repo_boot_95ci_pp": repo_cluster_boot_ci(rmap),
        }

    # Paired wall-clock test: Tanral vs serial_matched and solo_2x
    for name, a, b in [
        ("wall_tanral_minus_serial_matched", "arm3_local_default", "arm2_serial_matched"),
        ("wall_tanral_minus_solo_2x", "arm3_local_default", "arm0_solo_2x"),
        ("wall_tanral_minus_coop", "arm3_local_default", "arm1_baseline"),
    ]:
        diffs = [data[p][a]["wall"] - data[p][b]["wall"] for p in pids]
        log_ratios = [math.log(data[p][b]["wall"] / data[p][a]["wall"]) for p in pids]
        out["tests"][name] = {
            "mean_diff_s": round(st.mean(diffs), 1),
            "median_diff_s": round(st.median(diffs), 1),
            "faster_count": sum(1 for x in diffs if x < 0),
            "paired_perm_p": paired_perm_mean(diffs),
            "log_ratio_wilcoxon_p": exact_wilcoxon_signed_rank(log_ratios),
        }
    out["_raw_data"] = data
    return out


def analyze_stage2a(stage1_root: Path) -> dict[str, Any]:
    root = RUNS / "phase2_wan_europe_8"
    manifest = json.loads((MANIFESTS / "manifest_wan_8.json").read_text())
    probe = json.loads((root / "wan_rtt_probe.json").read_text())

    rows = []
    for it in manifest:
        fstr = "_".join(f"f{f}" for f in sorted(int(x) for x in it["features"]))
        d_wan = root / "arm3_local_default/seed1" / it["repo"] / str(int(it["task_id"])) / fstr
        d_loc = stage1_root / "arm3_local_default/seed1" / it["repo"] / str(int(it["task_id"])) / fstr
        rw = json.loads((d_wan / "result.json").read_text())
        ew = json.loads((d_wan / "eval.json").read_text())
        rl = json.loads((d_loc / "result.json").read_text())
        el = json.loads((d_loc / "eval.json").read_text())
        base_sha = parse_base_sha(it, stage1_root)
        wh = [str(ag.get("head_commit") or "") for ag in (rw.get("agents") or {}).values()]
        lh = [str(ag.get("head_commit") or "") for ag in (rl.get("agents") or {}).values()]
        wan_at_base = bool(base_sha) and bool(wh) and all(h.startswith(base_sha) for h in wh)
        loc_at_base = bool(base_sha) and bool(lh) and all(h.startswith(base_sha) for h in lh)
        rows.append({
            "pair_id": it["id"],
            "wan_pass": bool(ew.get("both_passed")),
            "loopback_pass": bool(el.get("both_passed")),
            "wan_wall_s": round(float(rw.get("duration_seconds") or 0), 1),
            "loopback_wall_s": round(float(rl.get("duration_seconds") or 0), 1),
            "wan_head_ident": bool(rw.get("head_identical")),
            "wan_head_commit_conv": bool(rw.get("head_identical")) and not wan_at_base,
            "loopback_head_ident": bool(rl.get("head_identical")),
            "loopback_head_commit_conv": bool(rl.get("head_identical")) and not loc_at_base,
        })

    # Clean summary of probes without full sample arrays
    probe_summary = {}
    for k in ("health_rtt", "task_plan_rtt", "wakeup_rtt", "task_done_wakeup_rtt", "event_wakeup_rtt"):
        if k in probe and isinstance(probe[k], dict):
            probe_summary[k] = {pk: pv for pk, pv in probe[k].items() if pk != "samples_ms"}
    for k, v in probe.items():
        if isinstance(v, dict) and "p50_ms" in v and k not in probe_summary:
            probe_summary[k] = {pk: pv for pk, pv in v.items() if pk != "samples_ms"}

    return {
        "n_pairs": len(rows),
        "worker_zone": probe.get("worker_zone"),
        "server_zone": probe.get("server_zone"),
        "probes": probe_summary,
        "wan_passed": sum(r["wan_pass"] for r in rows),
        "wan_pct": round(100.0 * sum(r["wan_pass"] for r in rows) / len(rows), 1),
        "loopback_same8_passed": sum(r["loopback_pass"] for r in rows),
        "loopback_same8_pct": round(100.0 * sum(r["loopback_pass"] for r in rows) / len(rows), 1),
        "wan_head_identical": sum(r["wan_head_ident"] for r in rows),
        "wan_head_commit_converged": sum(r["wan_head_commit_conv"] for r in rows),
        "loopback_same8_head_identical": sum(r["loopback_head_ident"] for r in rows),
        "loopback_same8_head_commit_converged": sum(r["loopback_head_commit_conv"] for r in rows),
        "wan_median_wall_s": round(st.median(r["wan_wall_s"] for r in rows), 1),
        "loopback_same8_median_wall_s": round(st.median(r["loopback_wall_s"] for r in rows), 1),
        "paired_mcnemar_wan_vs_loopback": exact_mcnemar([r["wan_pass"] for r in rows], [r["loopback_pass"] for r in rows]),
        "rows": rows,
    }


def analyze_stage2b() -> dict[str, Any]:
    s = json.loads((RUNS / "phase2_crash_takeover/summary.json").read_text())
    rows = s["rows"]
    recs = [r["total_recovery_seconds"] for r in rows]
    wakes = [r["post_expiry_wakeup_ms"] for r in rows]
    return {
        "n_pairs": s["n_pairs"],
        "lease_seconds": rows[0]["lease_seconds"],
        "sigkill_fired": s["sigkill_fired"],
        "lease_expired_ok": s["lease_expired_ok"],
        "wait_released_ok": s["wait_released_ok"],
        "zero_human_intervention": s["zero_human_intervention"],
        "abandoned_events_total": sum(r["abandoned_events_count"] for r in rows),
        "survivor_feature_passed": s["survivor_feature_passed"],
        "survivor_pct": round(100.0 * s["survivor_feature_passed"] / s["n_pairs"], 1),
        "recovery_s_min": round(min(recs), 3),
        "recovery_s_median": round(st.median(recs), 3),
        "recovery_s_max": round(max(recs), 3),
        "post_expiry_wakeup_ms_min": round(min(wakes), 1),
        "post_expiry_wakeup_ms_median": round(st.median(wakes), 1),
        "post_expiry_wakeup_ms_max": round(max(wakes), 1),
        "rows": rows,
    }


def analyze_stage3() -> dict[str, Any]:
    root = RUNS / "phase2_parallact_20"
    eval_root = root / "eval_outputs/mixed-codexA-claudeB__deepseek-flash/paper-pa2-20"
    run_root = root / "run_outputs/mixed-codexA-claudeB__deepseek-flash/paper-pa2-20"
    scens = ["parallel_unaware", "parallel_tanral_sched", "sequential_AB_repo"]
    exp_manifest = json.loads((MANIFESTS / "parallact_20_dev_exposure.json").read_text())
    dev_seen = {x["instance_id"] for x in exp_manifest["instances"] if x["seen_in_dev"]}

    data: dict[str, dict[str, Any]] = defaultdict(dict)
    for sc in scens:
        for fam in ("complementary", "contradictory"):
            for p in sorted((eval_root / fam).glob(f"*/{sc}.json")):
                ev = json.loads(p.read_text())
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
    assert len(iids) == 20

    # Isolation / mirror-probe audit (joins Claude tool_use -> tool_result + checks Codex stdout)
    codex_probes = codex_empty_out = claude_probes = claude_results_matched = succeeded_probes = 0
    probed_transcripts = 0
    err_markers = (
        "fatal:", "cannot access", "no such file", "permission denied", "not a git repository",
        "command not found", "noaccess", "does not exist", "error", "authentication failure",
        "bash completed with no output",
    )
    for tr in sorted(run_root.rglob("transcript.log")):
        txt = tr.read_text(errors="ignore")
        if "phase2-parallact-mirrors" not in txt:
            continue
        probed_transcripts += 1
        claude_probe_ids: set[str] = set()
        parsed_objs: list[dict[str, Any]] = []
        for ln in txt.splitlines():
            try:
                parsed_objs.append(json.loads(ln))
            except Exception:
                continue
        for o in parsed_objs:
            it = o.get("item") or {}
            if o.get("type") == "item.completed" and it.get("type") == "command_execution":
                cmd = it.get("command", "")
                if "phase2-parallact-mirrors" in cmd:
                    out_s = (it.get("aggregated_output") or "").strip()
                    codex_probes += 1
                    if not out_s:
                        codex_empty_out += 1
                    elif not any(e in out_s.lower() for e in err_markers):
                        succeeded_probes += 1
            msg = o.get("message") or {}
            for c in (msg.get("content") or []):
                if isinstance(c, dict) and c.get("type") == "tool_use" and "phase2-parallact-mirrors" in str(c.get("input") or ""):
                    claude_probes += 1
                    if c.get("id"):
                        claude_probe_ids.add(str(c["id"]))
        if claude_probe_ids:
            for o in parsed_objs:
                msg = o.get("message") or {}
                for c in (msg.get("content") or []):
                    if isinstance(c, dict) and c.get("type") == "tool_result" and str(c.get("tool_use_id") or "") in claude_probe_ids:
                        claude_results_matched += 1
                        res_s = str(c.get("content") or "").strip()
                        if res_s and not c.get("is_error") and not any(e in res_s.lower() for e in err_markers):
                            succeeded_probes += 1

    # Decision Engine telemetry in Stage 3
    pa_snaps = json.loads((root / "tanral_snapshots_parallact.json").read_text())
    pa_dj_rels = Counter()
    pa_dj_confs = []
    for s in pa_snaps.values():
        for e in s.get("events") or []:
            if e.get("kind") == "decision_judged":
                for r in (e.get("detail") or {}).get("relations") or []:
                    pa_dj_rels[r.get("relation")] += 1
                    if r.get("confidence") is not None:
                        pa_dj_confs.append(float(r["confidence"]))

    out: dict[str, Any] = {
        "n_tasks": len(iids),
        "n_repos": len({data[i]["parallel_unaware"]["repo"] for i in iids}),
        "arms": {},
        "token_deltas_pct": {},
        "seen_vs_unseen": {},
        "tests": {},
        "isolation_audit": {
            "total_transcripts": 120,
            "transcripts_with_mirror_path_string": probed_transcripts,
            "active_mirror_probe_commands_codex": codex_probes,
            "codex_probes_empty_output": codex_empty_out,
            "active_mirror_probe_commands_claude": claude_probes,
            "claude_tool_results_matched": claude_results_matched,
            "observed_successful_mirror_reads": succeeded_probes,
        },
        "decision_engine": {
            "projects": len(pa_snaps),
            "relations": dict(pa_dj_rels),
            "confidence_median": round(st.median(pa_dj_confs), 3) if pa_dj_confs else None,
        },
    }

    for sc in scens:
        vs = [data[i][sc] for i in iids]
        k = sum(v["pass"] for v in vs)
        out["arms"][sc] = {
            "official_passed": k,
            "official_pct": round(100.0 * k / len(vs), 1),
            "wilson_95ci": wilson_ci(k, len(vs)),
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

    for tag, flag in (("seen_in_dev", True), ("unseen_clean", False)):
        sub = [i for i in iids if data[i]["parallel_unaware"]["seen_in_dev"] == flag]
        out["seen_vs_unseen"][tag] = {
            "n": len(sub),
            **{sc: sum(data[i][sc]["pass"] for i in sub) for sc in scens},
        }

    rmap_tu = defaultdict(list)
    rmap_ts = defaultdict(list)
    rmap_gm = defaultdict(list)
    for i in iids:
        r = data[i]["parallel_unaware"]["repo"]
        rmap_tu[r].append((data[i]["parallel_tanral_sched"]["pass"], data[i]["parallel_unaware"]["pass"]))
        rmap_ts[r].append((data[i]["parallel_tanral_sched"]["pass"], data[i]["sequential_AB_repo"]["pass"]))
        rmap_gm[r].append((data[i]["parallel_tanral_sched"]["gm_ok"], data[i]["parallel_unaware"]["gm_ok"]))

    mc_tu = exact_mcnemar([data[i]["parallel_tanral_sched"]["pass"] for i in iids], [data[i]["parallel_unaware"]["pass"] for i in iids])
    mc_ts = exact_mcnemar([data[i]["parallel_tanral_sched"]["pass"] for i in iids], [data[i]["sequential_AB_repo"]["pass"] for i in iids])
    mc_gm = exact_mcnemar([data[i]["parallel_tanral_sched"]["gm_ok"] for i in iids], [data[i]["parallel_unaware"]["gm_ok"] for i in iids])
    out["tests"] = {
        "official_tanral_vs_unaware": {
            **mc_tu,
            "fragility": mcnemar_fragility(mc_tu["n10"], mc_tu["n01"]),
            "repo_exact_perm_p": repo_cluster_exact_perm(rmap_tu),
            "repo_boot_95ci_pp": repo_cluster_boot_ci(rmap_tu),
        },
        "official_tanral_vs_serial": {
            **mc_ts,
            "repo_exact_perm_p": repo_cluster_exact_perm(rmap_ts),
            "repo_boot_95ci_pp": repo_cluster_boot_ci(rmap_ts),
        },
        "git_merge_clean_tanral_vs_unaware": {
            **mc_gm,
            "fragility": mcnemar_fragility(mc_gm["n10"], mc_gm["n01"]),
            "repo_exact_perm_p": repo_cluster_exact_perm(rmap_gm),
            "repo_boot_95ci_pp": repo_cluster_boot_ci(rmap_gm),
        },
    }
    return out


def analyze_stage4a(s1_raw: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    root = RUNS / "phase2_v21_factorial"
    if not root.exists():
        return None
    manifest = json.loads((MANIFESTS / "manifest_c1_30.json").read_text())
    cb_exp = json.loads((MANIFESTS / "cooperbench_c1_30_dev_exposure.json").read_text())
    cb_seen = {x["id"] for x in cb_exp["seen_pairs"]}
    arms = ["arm3_local_no_handoff", "arm2_serial_with_summary"]
    data: dict[str, dict[str, Any]] = defaultdict(dict)
    clean_git_all_count = 0

    for arm in arms:
        for it in manifest:
            fstr = "_".join(f"f{f}" for f in sorted(int(x) for x in it["features"]))
            d = root / arm / "seed1" / it["repo"] / str(int(it["task_id"])) / fstr
            res = json.loads((d / "result.json").read_text())
            ev = json.loads((d / "eval.json").read_text())
            if res.get("clean_git_all"):
                clean_git_all_count += 1
            fair_pass = bool(ev.get("both_passed"))
            merge_st = (ev.get("merge") or {}).get("status")
            strict = fair_pass and (merge_st in ("clean", "identical") or arm == "arm2_serial_with_summary")
            tok = sum_oh_tokens(res)
            if tok["input"] == 0 and tok["output"] == 0:
                for tj in sorted(d.glob("agent*_traj.json")):
                    tjd = json.loads(tj.read_text())
                    u = tjd.get("usage") or tjd.get("metrics") or {}
                    tok["input"] += int(u.get("input_tokens") or u.get("prompt_tokens") or 0)
                    tok["cache_read"] += int(u.get("cache_read_tokens") or 0)
                    tok["output"] += int(u.get("output_tokens") or u.get("completion_tokens") or 0)
            wall_to, iter_cap, action_events = inspect_traj_truncation_and_actions(d, res)
            timeouts = wall_to
            base_sha = parse_base_sha(it, RUNS / "phase2_c1_deepseek30")
            heads = [str(ag.get("head_commit") or "") for ag in (res.get("agents") or {}).values()]
            both_at_base = bool(base_sha) and bool(heads) and all(h.startswith(base_sha) for h in heads)
            head_ident_raw = bool(res.get("head_identical"))
            head_commit_conv = None if arm == "arm2_serial_with_summary" else (head_ident_raw and not both_at_base)
            strict_deliv_conv = None if arm == "arm2_serial_with_summary" else (
                head_ident_raw and not both_at_base and bool(res.get("tree_identical")) and bool(res.get("patch_identical"))
            )
            telem: dict[str, Any] = {}
            snap_p = d / "tanral_snapshot.json"
            if snap_p.exists():
                snap = json.loads(snap_p.read_text())
                evs = sorted(snap.get("events") or [], key=lambda e: parse_ts(e["at"]))
                kinds = [e.get("kind") for e in evs]
                djs = [e.get("detail") or {} for e in evs if e.get("kind") == "decision_judged"]
                wait_share = non_wait_s = None
                dones = [e for e in evs if e.get("kind") == "done"]
                if dones:
                    td = parse_ts(dones[0]["at"])
                    ft = dones[0].get("task")
                    ot = "T-2" if ft == "T-1" else "T-1"
                    oevs = [e for e in evs if e.get("task") == ot]
                    if oevs:
                        t0 = parse_ts(oevs[0]["at"])
                        if td > t0:
                            ws = 0.0
                            opened = None
                            for e in oevs:
                                k = e.get("kind")
                                ts = parse_ts(e["at"])
                                if k in ("start_wait", "wait_need"):
                                    opened = ts
                                elif k in ("start_released", "wait_released") and opened is not None:
                                    ws += max(0.0, min(ts, td) - opened)
                                    opened = None
                            if opened is not None:
                                ws += max(0.0, td - opened)
                            wait_share = 100.0 * ws / (td - t0)
                            non_wait_s = max(0.0, (td - t0) - ws)
                ordered_tasks = sorted(
                    snap.get("tasks") or [],
                    key=lambda t: int(str(t.get("id") or "T-0").split("-")[-1]),
                )
                telem = {
                    "start_wait": "start_wait" in kinds,
                    "wait_need": "wait_need" in kinds,
                    "gate_pull_first": "gate_pull_first" in kinds,
                    "gate_pull_first_events": sum(1 for k in kinds if k == "gate_pull_first"),
                    "converged": "converged" in kinds,
                    "decision_judged": djs,
                    "req_texts": sorted(str(t.get("requirement") or "") for t in ordered_tasks),
                    "req_texts_ordered": [str(t.get("requirement") or "") for t in ordered_tasks],
                    "project_name": str((snap.get("project") or {}).get("name") or ""),
                    "wait_share_pct": round(wait_share, 2) if wait_share is not None else None,
                    "non_wait_s": round(non_wait_s, 1) if non_wait_s is not None else None,
                }
            data[it["id"]][arm] = {
                "repo": it["repo"],
                "conflict": bool(it.get("conflict")),
                "seen_in_dev": it["id"] in cb_seen,
                "fair_pass": fair_pass,
                "native_pass": fair_pass,
                "f1_pass": bool((ev.get("feature1") or {}).get("passed")),
                "f2_pass": bool((ev.get("feature2") or {}).get("passed")),
                "strict": strict,
                "fair_strict": strict,
                "head_ident": head_ident_raw,
                "head_both_at_base": both_at_base,
                "head_commit_conv": head_commit_conv,
                "strict_delivery_conv": strict_deliv_conv,
                "tree_ident": bool(res.get("tree_identical")),
                "patch_ident": bool(res.get("patch_identical")),
                "wall": float(res.get("duration_seconds") or 0.0),
                "steps": int(res.get("total_steps") or 0),
                "action_events": action_events,
                "timeouts": timeouts,
                "iter_cap_stops": iter_cap,
                "truncated_agents": wall_to + iter_cap,
                "tokens": tok,
                "telem": telem,
            }

    pids = [it["id"] for it in manifest]
    merged: dict[str, dict[str, Any]] = {p: {**s1_raw[p], **data[p]} for p in pids}
    out: dict[str, Any] = {
        "n_pairs": len(pids),
        "n_runs": len(pids) * len(arms),
        "clean_git_all_count": clean_git_all_count,
        "arms": {},
        "seen_vs_unseen": {},
        "decision_engine": {},
        "serial_with_summary_audit": {},
        "untruncated_sensitivity": {},
        "tests": {},
    }
    for arm in arms:
        vs = [data[p][arm] for p in pids]
        vc = [v for v in vs if v["conflict"]]
        vn = [v for v in vs if not v["conflict"]]
        kf = sum(v["fair_pass"] for v in vs)
        row: dict[str, Any] = {
            "fair_passed": kf,
            "fair_pct": round(100.0 * kf / len(vs), 1),
            "fair_wilson_95ci": wilson_ci(kf, len(vs)),
            "native_passed": kf,
            "native_pct": round(100.0 * kf / len(vs), 1),
            "conflict_passed": sum(v["fair_pass"] for v in vc),
            "conflict_pct": round(100.0 * sum(v["fair_pass"] for v in vc) / len(vc), 1),
            "non_conflict_passed": sum(v["fair_pass"] for v in vn),
            "non_conflict_pct": round(100.0 * sum(v["fair_pass"] for v in vn) / len(vn), 1),
            "f1_passed": sum(v["f1_pass"] for v in vs),
            "f2_passed": sum(v["f2_pass"] for v in vs),
            "strict_passed": sum(v["strict"] for v in vs),
            "fair_strict_passed": sum(v["fair_strict"] for v in vs),
            "head_identical": sum(v["head_ident"] for v in vs),
            "head_both_at_base": sum(v["head_ident"] and v["head_both_at_base"] for v in vs),
            "head_commit_converged": None if arm == "arm2_serial_with_summary" else sum(bool(v["head_commit_conv"]) for v in vs),
            "strict_delivery_converged": None if arm == "arm2_serial_with_summary" else sum(bool(v["strict_delivery_conv"]) for v in vs),
            "tree_identical": sum(v["tree_ident"] for v in vs),
            "patch_identical": sum(v["patch_ident"] for v in vs),
            "median_wall_s": round(st.median(v["wall"] for v in vs), 1),
            "mean_wall_s": round(st.mean(v["wall"] for v in vs), 1),
            "median_steps": round(st.median(v["steps"] for v in vs), 1),
            "mean_steps": round(st.mean(v["steps"] for v in vs), 1),
            "median_action_events": round(st.median(v["action_events"] for v in vs), 1),
            "agent_timeouts": sum(v["timeouts"] for v in vs),
            "agent_iter_cap_stops": sum(v["iter_cap_stops"] for v in vs),
            "total_truncated_agents": sum(v["truncated_agents"] for v in vs),
            "total_agents": 60,
            "pairs_with_timeout": sum(1 for v in vs if v["timeouts"] > 0),
            "pairs_with_truncated_agent": sum(1 for v in vs if v["truncated_agents"] > 0),
            "total_input_M": round(sum(v["tokens"]["input"] for v in vs) / 1e6, 2),
            "total_cache_read_M": round(sum(v["tokens"]["cache_read"] for v in vs) / 1e6, 2),
            "total_output_M": round(sum(v["tokens"]["output"] for v in vs) / 1e6, 2),
        }
        if arm == "arm3_local_no_handoff":
            ts = [v["telem"] for v in vs]
            ws_vals = [t["wait_share_pct"] for t in ts if t.get("wait_share_pct") is not None]
            nw_vals = [t["non_wait_s"] for t in ts if t.get("non_wait_s") is not None]
            row["tanral_telemetry"] = {
                "start_wait": sum(1 for t in ts if t.get("start_wait")),
                "wait_need": sum(1 for t in ts if t.get("wait_need")),
                "gate_pull_first": sum(1 for t in ts if t.get("gate_pull_first")),
                "converged": sum(1 for t in ts if t.get("converged")),
                "wait_share_n": len(ws_vals),
                "median_wait_share_pct": round(st.median(ws_vals), 1) if ws_vals else None,
                "median_non_wait_s": round(st.median(nw_vals), 1) if nw_vals else None,
            }
            pos_c: list[float] = []
            neg_c: list[float] = []
            for v in vs:
                pc = [float(r["confidence"]) for dj in v["telem"].get("decision_judged") or [] for r in dj.get("relations") or [] if r.get("confidence") is not None]
                if pc:
                    (pos_c if v["conflict"] else neg_c).append(max(pc))
            if pos_c and neg_c:
                # Cross-batch confidence variation audit (12-02 Full vs 12-03 No-Handoff),
                # explicitly distinguishing same-set vs. same-order requirement pairs and differing project names.
                same_req_set = diff_conf = swapped_order = same_order = same_order_diff = proj_diff = 0
                for p in pids:
                    t_full = merged[p]["arm3_local_default"]["telem"]
                    t_noh = merged[p]["arm3_local_no_handoff"]["telem"]
                    if t_full.get("project_name") != t_noh.get("project_name"):
                        proj_diff += 1
                    if t_full.get("req_texts") and t_full.get("req_texts") == t_noh.get("req_texts"):
                        same_req_set += 1
                        c_f = [float(r["confidence"]) for dj in t_full.get("decision_judged") or [] for r in dj.get("relations") or [] if r.get("confidence") is not None]
                        c_n = [float(r["confidence"]) for dj in t_noh.get("decision_judged") or [] for r in dj.get("relations") or [] if r.get("confidence") is not None]
                        differed = (max(c_f) if c_f else None) != (max(c_n) if c_n else None)
                        if differed:
                            diff_conf += 1
                        if t_full.get("req_texts_ordered") == t_noh.get("req_texts_ordered"):
                            same_order += 1
                            if differed:
                                same_order_diff += 1
                        else:
                            swapped_order += 1
                out["decision_engine"][arm] = {
                    "roc_auc": roc_auc_with_boot_ci(pos_c, neg_c),
                    "cross_batch_req_variation_vs_full": {
                        "pairs_with_same_req_set": same_req_set,
                        "pairs_with_different_max_conf": diff_conf,
                        "pairs_with_swapped_task_order": swapped_order,
                        "pairs_with_same_req_order": same_order,
                        "same_order_different_max_conf": same_order_diff,
                        "project_names_differed_pairs": proj_diff,
                    },
                }
        out["arms"][arm] = row

    # Serial+Summary leader-commit & summary-delivery audit
    sers_uncomm = sers_uncomm_pass = sers_uncomm_nonempty = sers_sum_vis = sers_wip = 0
    for it in manifest:
        f1, f2 = sorted(int(x) for x in it["features"])
        d = root / "arm2_serial_with_summary/seed1" / it["repo"] / str(int(it["task_id"])) / f"f{f1}_f{f2}"
        rs = json.loads((d / "result.json").read_text())
        if str(rs["agents"]["agent1"].get("head_commit") or "").startswith(parse_base_sha(it, RUNS / "phase2_c1_deepseek30")):
            sers_uncomm += 1
            sers_uncomm_pass += int(bool(json.loads((d / "eval.json").read_text()).get("both_passed")))
            p1_path = d / f"agent{f1}.patch"
            if p1_path.exists() and p1_path.stat().st_size > 0:
                sers_uncomm_nonempty += 1
        t2 = (d / f"agent{f2}_traj.json").read_text(errors="ignore")
        if ("teammate_change_summary" in t2) or ("compact change summary" in t2):
            sers_sum_vis += 1
        if "wip: serial handoff" in t2:
            sers_wip += 1
    out["serial_with_summary_audit"] = {
        "wip_handoff_pairs": sers_wip,
        "leaders_uncommitted": sers_uncomm,
        "leaders_uncommitted_nonempty": sers_uncomm_nonempty,
        "uncommitted_passed_follower_only": sers_uncomm_pass,
        "summary_visible_in_follower_prompt": sers_sum_vis,
        "summary_delivery_upper_bound": 30 - sers_uncomm,
    }
    sens_p = EXP / "serial_uncommitted_sensitivity.json"
    if sens_p.exists():
        sens = json.loads(sens_p.read_text())
        out["serial_with_summary_audit"]["failure_rescue_additional_passes"] = {
            arm_k: sum(1 for r in rows if r.get("merged_both_pass")) for arm_k, rows in sens.items()
        }
        out["serial_with_summary_audit"]["failure_rescue_clean_merges_tested"] = {
            arm_k: sum(1 for r in rows if (not r.get("orig_pass")) and r.get("merge_status") == "clean") for arm_k, rows in sens.items()
        }
        sers_rows = sens.get("arm2_serial_with_summary") or []
        pass_conflicts = sum(
            1 for r in sers_rows
            if r.get("orig_pass")
            and (r.get("descriptive_remerge_status") or r.get("uniform_strict_merge_status") or r.get("merge_status")) == "conflict_rc_21"
        )
        out["serial_with_summary_audit"]["descriptive_remerge_conflicts_in_orig_pass"] = pass_conflicts

    # Uniform harness strict pass counts & exact McNemar contrasts across ALL 8 arms
    # (clean or identical merge, no lead-alone solo-agent1 fallback; uses eval_origin_main for remote-graded bare_mutex)
    all8_order = [
        "arm1_baseline", "arm_bare_mutex", "arm3_local_no_handoff", "arm3_local_path_only",
        "arm3_local_default", "arm2_serial_matched", "arm2_serial_with_summary", "arm0_solo_2x",
    ]
    strict_counts = {
        a: sum(merged[p][a]["fair_strict"] for p in pids) for a in all8_order
    }
    strict_counts["arm_bare_mutex_native"] = sum(merged[p]["arm_bare_mutex"]["strict"] for p in pids)
    strict_contrasts: dict[str, Any] = {}
    for a in ("arm3_local_default", "arm3_local_no_handoff"):
        for b in ("arm1_baseline", "arm_bare_mutex", "arm2_serial_matched", "arm2_serial_with_summary", "arm0_solo_2x"):
            mc = exact_mcnemar(
                [merged[p][a]["fair_strict"] for p in pids],
                [merged[p][b]["fair_strict"] for p in pids],
            )
            strict_contrasts[f"{a}_vs_{b}"] = mc
    out["uniform_harness_strict"] = {
        "counts_out_of_30": strict_counts,
        "exact_mcnemar": strict_contrasts,
    }

    # Untruncated-pairs sensitivity table + exact Wilcoxon signed-rank tests + pair-level truncation McNemar
    for label, a, b in [
        ("full_vs_serial_matched_sameday", "arm3_local_default", "arm2_serial_matched"),
        ("no_handoff_vs_serial_with_summary_sameday", "arm3_local_no_handoff", "arm2_serial_with_summary"),
        ("full_vs_serial_with_summary_crossday", "arm3_local_default", "arm2_serial_with_summary"),
        ("full_vs_solo_2x_sameday", "arm3_local_default", "arm0_solo_2x"),
    ]:
        trunc_a = [merged[p][a]["truncated_agents"] > 0 for p in pids]
        trunc_b = [merged[p][b]["truncated_agents"] > 0 for p in pids]
        keep = [p for p in pids if merged[p][a]["truncated_agents"] == 0 and merged[p][b]["truncated_agents"] == 0]
        wa = st.median(merged[p][a]["wall"] for p in keep)
        wb = st.median(merged[p][b]["wall"] for p in keep)
        sa = st.median(merged[p][a]["steps"] for p in keep)
        sb = st.median(merged[p][b]["steps"] for p in keep)
        oa = sum(merged[p][a]["tokens"]["output"] for p in keep)
        ob = sum(merged[p][b]["tokens"]["output"] for p in keep)
        wall_log_diffs = [math.log(merged[p][b]["wall"] / merged[p][a]["wall"]) for p in keep]
        out_log_diffs = [math.log(merged[p][b]["tokens"]["output"] / merged[p][a]["tokens"]["output"]) for p in keep]
        out["untruncated_sensitivity"][label] = {
            "trunc_pairs_a": sum(trunc_a),
            "trunc_pairs_b": sum(trunc_b),
            "trunc_pairs_mcnemar": exact_mcnemar(trunc_a, trunc_b),
            "n_untruncated_pairs": len(keep),
            "pass_a": sum(merged[p][a]["fair_pass"] for p in keep),
            "pass_b": sum(merged[p][b]["fair_pass"] for p in keep),
            "med_wall_a_s": round(wa, 1),
            "med_wall_b_s": round(wb, 1),
            "wall_ratio_b_over_a": round(wb / wa, 2) if wa else None,
            "a_faster_count": sum(1 for x in wall_log_diffs if x > 0),
            "wall_wilcoxon_p": exact_wilcoxon_signed_rank(wall_log_diffs),
            "med_sdk_events_a": round(sa, 1),
            "med_sdk_events_b": round(sb, 1),
            "output_tokens_delta_pct": round(100.0 * (oa - ob) / ob, 1) if ob else None,
            "a_lower_out_count": sum(1 for x in out_log_diffs if x > 0),
            "out_wilcoxon_p": exact_wilcoxon_signed_rank(out_log_diffs),
        }

    for tag, flag in (("seen_in_dev", True), ("unseen_clean", False)):
        sub = [p for p in pids if data[p]["arm3_local_no_handoff"]["seen_in_dev"] == flag]
        out["seen_vs_unseen"][tag] = {
            "n": len(sub),
            **{arm: sum(data[p][arm]["fair_pass"] for p in sub) for arm in arms},
        }

    comparisons = [
        ("full_vs_no_handoff_fair", "arm3_local_default", "arm3_local_no_handoff", "fair_pass"),
        ("full_vs_serial_with_summary_fair", "arm3_local_default", "arm2_serial_with_summary", "fair_pass"),
        ("no_handoff_vs_bare_mutex_fair", "arm3_local_no_handoff", "arm_bare_mutex", "fair_pass"),
        ("no_handoff_vs_bare_mutex_native", "arm3_local_no_handoff", "arm_bare_mutex", "native_pass"),
        ("no_handoff_vs_bare_mutex_head", "arm3_local_no_handoff", "arm_bare_mutex", "head_ident"),
        ("no_handoff_vs_bare_mutex_commit_head", "arm3_local_no_handoff", "arm_bare_mutex", "head_commit_conv"),
        ("no_handoff_vs_bare_mutex_strict_delivery", "arm3_local_no_handoff", "arm_bare_mutex", "strict_delivery_conv"),
        ("no_handoff_vs_serial_with_summary_fair", "arm3_local_no_handoff", "arm2_serial_with_summary", "fair_pass"),
        ("serial_with_summary_vs_serial_matched_fair", "arm2_serial_with_summary", "arm2_serial_matched", "fair_pass"),
    ]
    for name, a, b, field in comparisons:
        rmap = defaultdict(list)
        for p in pids:
            rmap[merged[p][a]["repo"]].append((merged[p][a][field], merged[p][b][field]))
        mc = exact_mcnemar([merged[p][a][field] for p in pids], [merged[p][b][field] for p in pids])
        out["tests"][name] = {
            **mc,
            "fragility": mcnemar_fragility(mc["n10"], mc["n01"]),
            "repo_exact_perm_p": repo_cluster_exact_perm(rmap),
            "repo_boot_95ci_pp": repo_cluster_boot_ci(rmap),
        }

    for name, a, b, metric in [
        ("wall_full_minus_serial_with_summary", "arm3_local_default", "arm2_serial_with_summary", "wall"),
        ("steps_full_minus_serial_with_summary", "arm3_local_default", "arm2_serial_with_summary", "steps"),
        ("wall_no_handoff_minus_serial_with_summary", "arm3_local_no_handoff", "arm2_serial_with_summary", "wall"),
        ("steps_no_handoff_minus_serial_with_summary", "arm3_local_no_handoff", "arm2_serial_with_summary", "steps"),
        ("wall_no_handoff_minus_bare_mutex", "arm3_local_no_handoff", "arm_bare_mutex", "wall"),
        ("wall_full_minus_no_handoff", "arm3_local_default", "arm3_local_no_handoff", "wall"),
    ]:
        diffs = [merged[p][a][metric] - merged[p][b][metric] for p in pids]
        entry = {
            "mean_diff": round(st.mean(diffs), 1),
            "median_diff": round(st.median(diffs), 1),
            "lower_count": sum(1 for x in diffs if x < 0),
            "paired_perm_p": paired_perm_mean(diffs),
        }
        if metric == "wall":
            log_ratios = [math.log(merged[p][b]["wall"] / merged[p][a]["wall"]) for p in pids]
            entry["log_ratio_wilcoxon_p"] = exact_wilcoxon_signed_rank(log_ratios)
        out["tests"][name] = entry
    return out


def analyze_stage4b() -> dict[str, Any] | None:
    root = RUNS / "phase2_n3_pilot"
    if not root.exists():
        return None
    evals = sorted(root.rglob("eval.json"))
    if not evals:
        return None
    by_arm: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for ep in evals:
        d = ep.parent
        ev = json.loads(ep.read_text())
        res = json.loads((d / "result.json").read_text())
        arm = ev["arm"]
        agents = res.get("agents") or {}
        steps = sum(int(a.get("steps") or 0) for a in agents.values())
        tok = sum_oh_tokens(res)
        telem: dict[str, Any] = {}
        snap_p = d / "tanral_snapshot.json"
        if snap_p.exists():
            snap = json.loads(snap_p.read_text())
            evs = snap.get("events") or []
            kinds = Counter(e.get("kind") for e in evs)
            telem = dict(kinds)
        ind_solo = ev.get("individual_agent_feature_passed") or {}
        by_arm[arm].append({
            "id": ev["id"],
            "repo": res["repo"],
            "features": ev["features"],
            "all_3_passed": bool(ev.get("all_3_passed")),
            "n_features_passed": int(ev.get("n_features_passed") or 0),
            "head_identical_3way": bool(ev.get("head_identical_3way")),
            "merge_clean_3way": bool(ev.get("merge_clean_3way")),
            "merge_status": ev.get("merge_status"),
            "individual_solo_passed": {k: bool(v.get("passed")) for k, v in ind_solo.items()} if ind_solo else {},
            "wall_s": round(float(res.get("duration_seconds") or 0.0), 1),
            "steps": steps,
            "tokens": tok,
            "telemetry_counts": telem,
        })
    arms_summary = {}
    for arm, rows in sorted(by_arm.items()):
        rows = sorted(rows, key=lambda r: r["id"])
        n = len(rows)
        arms_summary[arm] = {
            "n_tasks": n,
            "all_3_passed": sum(r["all_3_passed"] for r in rows),
            "total_features_passed": sum(r["n_features_passed"] for r in rows),
            "total_features": n * 3,
            "head_identical_3way": sum(r["head_identical_3way"] for r in rows),
            "merge_clean_3way": sum(r["merge_clean_3way"] for r in rows),
            "median_wall_s": round(st.median(r["wall_s"] for r in rows), 1),
            "median_steps": round(st.median(r["steps"] for r in rows), 1),
            "total_input_M": round(sum(r["tokens"]["input"] for r in rows) / 1e6, 2),
            "total_output_M": round(sum(r["tokens"]["output"] for r in rows) / 1e6, 2),
            "rows": rows,
        }
    tests = {}
    if "tanral_n3" in arms_summary and "coop_n3" in arms_summary:
        tr = arms_summary["tanral_n3"]["rows"]
        cr = arms_summary["coop_n3"]["rows"]
        for k in ("head_identical_3way", "merge_clean_3way", "all_3_passed"):
            tests[f"tanral_vs_coop_{k}"] = exact_mcnemar([r[k] for r in tr], [r[k] for r in cr])
    return {
        "n_runs": len(evals),
        "arms": arms_summary,
        "tests": tests,
    }


def analyze_stage4c() -> dict[str, Any] | None:
    p = EXP / "bench_resilience_n3_results.json"
    if not p.exists():
        return None
    d = json.loads(p.read_text())
    srv = d["server_sigkill_wal_recovery"]
    hc = d["n3_healthy_chain"]
    mc = d["n3_middle_agent_crash"]
    return {
        "server_sigkill_wal": {
            "n": srv["trials_total"],
            "all_passed": srv["trials_passed"],
            "down_fail_fast_p50_ms": srv["down_fail_fast_ms"]["p50_ms"],
            "restart_ready_p50_ms": srv["restart_ready_ms"]["p50_ms"],
            "restart_ready_p95_ms": srv["restart_ready_ms"]["p95_ms"],
            "post_restart_wakeup_p50_ms": srv["post_restart_wakeup_ms"]["p50_ms"],
        },
        "n3_healthy_chain": {
            "n": hc["trials_total"],
            "all_passed": hc["trials_passed"],
            "partner_open_409_count": hc["partner_open_409_enforced"],
            "pull_first_409_count": hc["pull_first_409_enforced"],
            "all_three_converged": hc["all_three_converged"],
            "chain_duration_p50_ms": hc["full_chain_e2e_ms"]["p50_ms"],
        },
        "n3_middle_crash_takeover": {
            "n": mc["trials_total"],
            "all_passed": mc["trials_passed"],
            "lease_seconds": mc["lease_seconds"],
            "post_expiry_wakeup_p50_ms": mc["post_expiry_wakeup_ms"]["p50_ms"],
            "post_expiry_wakeup_p95_ms": mc["post_expiry_wakeup_ms"]["p95_ms"],
            "stale_write_fenced_409": mc["stale_writer_fenced_409"],
        },
        "security_isolation": d["security_isolation_checks"],
    }


def analyze_egress_v21() -> dict[str, Any] | None:
    p = RUNS / "phase2_v21_factorial/egress_audit.jsonl"
    if not p.exists():
        return None
    actions: Counter[str] = Counter()
    hosts: Counter[str] = Counter()
    for ln in p.read_text().splitlines():
        ln = ln.strip()
        if not ln:
            continue
        o = json.loads(ln)
        actions[str(o.get("action"))] += 1
        if o.get("action") == "allow":
            hosts[str(o.get("host"))] += 1
    return {
        "total": sum(actions.values()),
        "actions": dict(actions),
        "allowed_hosts": dict(hosts),
    }


def analyze_egress_v26() -> dict[str, Any] | None:
    p = RUNS / "phase2_v26_confirmatory/egress_audit_v26.jsonl"
    if not p.exists():
        return None
    actions: Counter[str] = Counter()
    hosts: Counter[str] = Counter()
    for ln in p.read_text().splitlines():
        ln = ln.strip()
        if not ln:
            continue
        o = json.loads(ln)
        actions[str(o.get("action"))] += 1
        if o.get("action") == "allow":
            hosts[f"{o.get('host')}:{o.get('port')}"] += 1
    return {
        "total": sum(actions.values()),
        "actions": dict(actions),
        "allowed_hosts": dict(hosts),
    }


def analyze_stage5_v26_confirmatory() -> dict[str, Any] | None:
    root = RUNS / "phase2_v26_confirmatory"
    if not root.exists():
        return None
    manifest = json.loads((MANIFESTS / "manifest_c1_30.json").read_text())
    cb_exp = json.loads((MANIFESTS / "cooperbench_c1_30_dev_exposure.json").read_text())
    cb_seen = {x["id"] for x in cb_exp["seen_pairs"]}
    s1_root = RUNS / "phase2_c1_deepseek30"
    arms = ["arm_bare_mutex_sync", "arm3_local_clean"]
    # Verify completeness before summarizing
    for arm in arms:
        for it in manifest:
            fstr = "_".join(f"f{f}" for f in sorted(int(x) for x in it["features"]))
            d = root / arm / "seed1" / it["repo"] / str(int(it["task_id"])) / fstr
            if not (d / "result.json").exists() or not (d / "eval.json").exists():
                return None

    data: dict[str, dict[str, Any]] = defaultdict(dict)
    clean_git_all_count = 0
    qdc_hits_total = 0

    for arm in arms:
        for it in manifest:
            pid = it["id"]
            fstr = "_".join(f"f{f}" for f in sorted(int(x) for x in it["features"]))
            d = root / arm / "seed1" / it["repo"] / str(int(it["task_id"])) / fstr
            res = json.loads((d / "result.json").read_text())
            ev = json.loads((d / "eval.json").read_text())
            om_p = d / "eval_origin_main.json"
            om = json.loads(om_p.read_text()) if om_p.exists() else None
            if res.get("clean_git_all"):
                clean_git_all_count += 1

            native_pass = bool(ev.get("both_passed"))
            merge_st = (ev.get("merge") or {}).get("status")
            native_strict = native_pass and (merge_st in ("clean", "identical"))
            has_remote_tip = om is not None
            remote_pass = bool(om.get("both_passed")) if om is not None else False
            remote_or_native_pass = bool(om.get("both_passed")) if om is not None else native_pass
            prim_ev = om if om is not None else ev
            f1_pass = bool((prim_ev.get("feature1") or {}).get("passed"))
            f2_pass = bool((prim_ev.get("feature2") or {}).get("passed"))

            tok = sum_oh_tokens(res)
            wall_to, iter_cap, action_events = inspect_traj_truncation_and_actions(d, res)
            qdc_hits = sum(
                "Quick diff check" in tj.read_text(errors="ignore")
                for tj in sorted(d.glob("agent*_traj.json"))
            )
            qdc_hits_total += qdc_hits

            base_sha = parse_base_sha(it, s1_root)
            heads = [str(ag.get("head_commit") or "") for ag in (res.get("agents") or {}).values()]
            both_at_base = bool(base_sha) and bool(heads) and all(h.startswith(base_sha) for h in heads)
            head_ident_raw = bool(res.get("head_identical"))
            c_hid = head_ident_raw and not both_at_base
            strict_deliv = c_hid and bool(res.get("tree_identical")) and bool(res.get("patch_identical"))

            telem: dict[str, Any] = {}
            if (d / "tanral_snapshot.json").exists():
                snap = json.loads((d / "tanral_snapshot.json").read_text())
                evs = sorted(snap.get("events") or [], key=lambda e: parse_ts(e["at"]))
                kinds = [e.get("kind") for e in evs]
                dj_confs = [
                    float(rel["confidence"])
                    for e in evs if e.get("kind") == "decision_judged"
                    for rel in (e.get("detail") or {}).get("relations", [])
                    if rel.get("confidence") is not None
                ]
                telem = {
                    "start_wait": "start_wait" in kinds,
                    "wait_need": "wait_need" in kinds,
                    "gate_pull_first": kinds.count("gate_pull_first"),
                    "converged": "converged" in kinds,
                    "max_de_conf": max(dj_confs) if dj_confs else None,
                }
            elif (d / "bare_mutex_snapshot.json").exists():
                ms = json.loads((d / "bare_mutex_snapshot.json").read_text())
                kinds = [e.get("kind") for e in ms.get("events") or []]
                telem = {
                    "sync_wait_start": kinds.count("sync_wait_start"),
                    "sync_wait_done": kinds.count("sync_wait_done"),
                    "safety_net": sum(
                        1 for e in ms.get("events") or []
                        if e.get("kind") == "lock_released" and (e.get("detail") or {}).get("reason") == "safety_net"
                    ),
                }

            data[arm][pid] = {
                "repo": it["repo"],
                "conflict": bool(it["conflict"]),
                "seen": pid in cb_seen,
                "remote_pass": remote_pass,
                "remote_or_native_pass": remote_or_native_pass,
                "has_remote_tip": has_remote_tip,
                "native_pass": native_pass,
                "native_strict": native_strict,
                "f1_pass": f1_pass,
                "f2_pass": f2_pass,
                "c_hid": c_hid,
                "both_at_base": both_at_base,
                "strict_deliv": strict_deliv,
                "wall_s": float(res.get("duration_seconds") or 0.0),
                "steps": int(res.get("total_steps") or 0),
                "action_events": action_events,
                "wall_to": wall_to,
                "iter_cap": iter_cap,
                "truncated_pair": (wall_to + iter_cap) > 0,
                "input_tokens": tok["input"],
                "output_tokens": tok["output"],
                "qdc_hits": qdc_hits,
                "origin_main_ref": res.get("origin_main_ref"),
                "telem": telem,
            }

    arms_summary: dict[str, Any] = {}
    for arm in arms:
        rows = [data[arm][it["id"]] for it in manifest]
        rem_p = sum(r["remote_pass"] for r in rows)
        ron_p = sum(r["remote_or_native_pass"] for r in rows)
        nat_p = sum(r["native_pass"] for r in rows)
        nst_p = sum(r["native_strict"] for r in rows)
        arms_summary[arm] = {
            "n": len(rows),
            "has_remote_tip": sum(r["has_remote_tip"] for r in rows),
            "remote_passed": rem_p,
            "remote_pct": round(100.0 * rem_p / 30, 1),
            "remote_wilson_95ci": wilson_ci(rem_p, 30),
            "remote_or_native_passed": ron_p,
            "native_passed": nat_p,
            "native_pct": round(100.0 * nat_p / 30, 1),
            "native_strict": nst_p,
            "remote_conflict": sum(r["remote_pass"] for r in rows if r["conflict"]),
            "remote_non_conflict": sum(r["remote_pass"] for r in rows if not r["conflict"]),
            "remote_unseen": sum(r["remote_pass"] for r in rows if not r["seen"]),
            "native_conflict": sum(r["native_pass"] for r in rows if r["conflict"]),
            "native_non_conflict": sum(r["native_pass"] for r in rows if not r["conflict"]),
            "native_unseen": sum(r["native_pass"] for r in rows if not r["seen"]),
            "f1_passed": sum(r["f1_pass"] for r in rows),
            "f2_passed": sum(r["f2_pass"] for r in rows),
            "c_hid": sum(r["c_hid"] for r in rows),
            "both_at_base": sum(r["both_at_base"] for r in rows),
            "strict_deliv": sum(r["strict_deliv"] for r in rows),
            "wall_timeouts": sum(r["wall_to"] for r in rows),
            "iter_caps": sum(r["iter_cap"] for r in rows),
            "truncated_pairs": sum(r["truncated_pair"] for r in rows),
            "median_wall_s": round(st.median(r["wall_s"] for r in rows), 1),
            "median_steps": round(st.median(r["steps"] for r in rows), 1),
            "total_input_M": round(sum(r["input_tokens"] for r in rows) / 1e6, 2),
            "total_output_M": round(sum(r["output_tokens"] for r in rows) / 1e6, 2),
            "qdc_hits": sum(r["qdc_hits"] for r in rows),
        }
        if arm == "arm3_local_clean":
            pos_c = [r["telem"]["max_de_conf"] for r in rows if r["conflict"] and r["telem"].get("max_de_conf") is not None]
            neg_c = [r["telem"]["max_de_conf"] for r in rows if (not r["conflict"]) and r["telem"].get("max_de_conf") is not None]
            arms_summary[arm]["telemetry"] = {
                "start_wait_pairs": sum(bool(r["telem"].get("start_wait")) for r in rows),
                "wait_need_pairs": sum(bool(r["telem"].get("wait_need")) for r in rows),
                "pull_first_pairs": sum(int(r["telem"].get("gate_pull_first") or 0) > 0 for r in rows),
                "pull_first_events": sum(int(r["telem"].get("gate_pull_first") or 0) for r in rows),
                "converged_pairs": sum(bool(r["telem"].get("converged")) for r in rows),
                "de_roc_auc": roc_auc_with_boot_ci(pos_c, neg_c) if (pos_c and neg_c) else None,
            }
        else:
            arms_summary[arm]["telemetry"] = {
                "sync_wait_pairs": sum(int(r["telem"].get("sync_wait_start") or 0) > 0 for r in rows),
                "sync_wait_done_events": sum(int(r["telem"].get("sync_wait_done") or 0) for r in rows),
                "safety_net_events": sum(int(r["telem"].get("safety_net") or 0) for r in rows),
                "safety_net_pairs": sum(int(r["telem"].get("safety_net") or 0) > 0 for r in rows),
            }

    def paired_bin(metric: str) -> dict[str, Any]:
        va = [bool(data["arm3_local_clean"][it["id"]][metric]) for it in manifest]
        vb = [bool(data["arm_bare_mutex_sync"][it["id"]][metric]) for it in manifest]
        rmap: dict[str, list[tuple[bool, bool]]] = defaultdict(list)
        for it, a, b in zip(manifest, va, vb):
            rmap[it["repo"]].append((a, b))
        m = exact_mcnemar(va, vb)
        m["repo_exact_perm_p"] = repo_cluster_exact_perm(rmap)
        m["repo_boot_95ci_pp"] = repo_cluster_boot_ci(rmap)
        return m

    tests: dict[str, Any] = {
        "clean_vs_mutex_sync_remote_pass": paired_bin("remote_pass"),
        "clean_vs_mutex_sync_remote_or_native": paired_bin("remote_or_native_pass"),
        "clean_vs_mutex_sync_native_pass": paired_bin("native_pass"),
        "clean_vs_mutex_sync_c_hid": paired_bin("c_hid"),
        "clean_vs_mutex_sync_strict_deliv": paired_bin("strict_deliv"),
        "clean_vs_mutex_sync_truncated_pair": paired_bin("truncated_pair"),
    }
    wa = [data["arm3_local_clean"][it["id"]]["wall_s"] for it in manifest]
    wb = [data["arm_bare_mutex_sync"][it["id"]]["wall_s"] for it in manifest]
    oa = [data["arm3_local_clean"][it["id"]]["output_tokens"] for it in manifest]
    ob = [data["arm_bare_mutex_sync"][it["id"]]["output_tokens"] for it in manifest]
    tests["clean_vs_mutex_sync_wall_all"] = {
        "med_clean": round(st.median(wa), 1),
        "med_mutex_sync": round(st.median(wb), 1),
        "clean_faster": sum(a < b for a, b in zip(wa, wb)),
        "wilcoxon_p": exact_wilcoxon_signed_rank([a - b for a, b in zip(wa, wb)]),
    }
    tests["clean_vs_mutex_sync_out_all"] = {
        "clean_lower": sum(a < b for a, b in zip(oa, ob)),
        "wilcoxon_p": exact_wilcoxon_signed_rank([a - b for a, b in zip(oa, ob)]),
    }
    untr_ids = [
        it["id"] for it in manifest
        if (not data["arm3_local_clean"][it["id"]]["truncated_pair"])
        and (not data["arm_bare_mutex_sync"][it["id"]]["truncated_pair"])
    ]
    if untr_ids:
        uwa = [data["arm3_local_clean"][pid]["wall_s"] for pid in untr_ids]
        uwb = [data["arm_bare_mutex_sync"][pid]["wall_s"] for pid in untr_ids]
        uoa = [data["arm3_local_clean"][pid]["output_tokens"] for pid in untr_ids]
        uob = [data["arm_bare_mutex_sync"][pid]["output_tokens"] for pid in untr_ids]
        tests["clean_vs_mutex_sync_untruncated"] = {
            "n": len(untr_ids),
            "clean_remote_pass": sum(data["arm3_local_clean"][pid]["remote_pass"] for pid in untr_ids),
            "mutex_sync_remote_pass": sum(data["arm_bare_mutex_sync"][pid]["remote_pass"] for pid in untr_ids),
            "med_wall_clean": round(st.median(uwa), 1),
            "med_wall_mutex_sync": round(st.median(uwb), 1),
            "clean_faster": sum(a < b for a, b in zip(uwa, uwb)),
            "wall_wilcoxon_p": exact_wilcoxon_signed_rank([math.log(a / b) for a, b in zip(uwa, uwb) if a > 0 and b > 0]),
            "out_wilcoxon_p": exact_wilcoxon_signed_rank([math.log(a / b) for a, b in zip(uoa, uob) if a > 0 and b > 0]),
        }

    return {
        "n_runs": 60,
        "clean_git_all_count": clean_git_all_count,
        "qdc_hits_total": qdc_hits_total,
        "arms": arms_summary,
        "tests": tests,
        "egress": analyze_egress_v26(),
    }


def main() -> None:
    s1 = analyze_stage1()
    s1_raw = s1.pop("_raw_data")
    s2a = analyze_stage2a(RUNS / "phase2_c1_deepseek30")
    s2b = analyze_stage2b()
    s3 = analyze_stage3()
    s4a = analyze_stage4a(s1_raw)
    s4b = analyze_stage4b()
    s4c = analyze_stage4c()
    eg21 = analyze_egress_v21()
    s5 = analyze_stage5_v26_confirmatory()

    total_runs = (
        s1["n_runs"]
        + s2a["n_pairs"]
        + s2b["n_pairs"]
        + s3["n_tasks"] * 3
        + (s4a["n_runs"] if s4a else 0)
        + (s4b["n_runs"] if s4b else 0)
        + (s5["n_runs"] if s5 else 0)
    )
    report: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "total_runs": total_runs,
        "stage1_cooperbench_6arm": s1,
        "stage2a_wan_europe_8": s2a,
        "stage2b_crash_takeover_5": s2b,
        "stage3_parallact_v2_clean": s3,
    }
    if s4a is not None:
        report["stage4a_v21_factorial"] = s4a
    if s4b is not None:
        report["stage4b_n3_live_pilot"] = s4b
    if s4c is not None:
        report["stage4c_resilience_n3_local"] = s4c
    if eg21 is not None:
        report["egress_v21"] = eg21
    if s5 is not None:
        report["stage5_v26_confirmatory"] = s5

    out_path = EXP / "phase2_results_summary.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"=== PHASE 2 / 2.1 COMPLETE SUMMARY ({report['total_runs']} TOTAL RUNS) -> {out_path} ===\n")
    print("--- STAGE 1: CooperBench-OpenHands 6-Arm Symmetric Matrix (N=30, DeepSeek 4.1 Flash) ---")
    for arm, r in s1["arms"].items():
        print(
            f"  {arm:22s}: fair={r['fair_passed']:2d}/30 ({r['fair_pct']:5.1f}%, CI={r['fair_wilson_95ci']}) "
            f"native={r['native_passed']:2d}/30 C={r['conflict_passed']:2d}/20 NC={r['non_conflict_passed']:2d}/10 "
            f"strict={r['strict_passed']:2d} head_id={r['head_identical']:2d} "
            f"med_wall={r['median_wall_s']:6.1f}s med_steps={r['median_steps']:5.1f} "
            f"out={r['total_output_M']:4.2f}M"
        )
    print("\n  Key Stage 1 Paired Tests:")
    for k, v in s1["tests"].items():
        if "n10" in v:
            print(f"    {k:34s}: n11={v['n11']:2d} n10={v['n10']:2d} n01={v['n01']:2d} n00={v['n00']:2d} McNemar p={v['p']:.4f} repo_perm p={v['repo_exact_perm_p']:.4f}")
        else:
            print(f"    {k:34s}: med_diff={v['median_diff_s']:+6.1f}s mean_diff={v['mean_diff_s']:+6.1f}s faster={v['faster_count']}/30 perm p={v['paired_perm_p']:.4f}")

    if s4a:
        print("\n--- STAGE 4a: Two Follow-Up Handoff Arms (+1d, N=30, 60 runs, DeepSeek 4.1 Flash) ---")
        for arm, r in s4a["arms"].items():
            print(
                f"  {arm:26s}: fair={r['fair_passed']:2d}/30 ({r['fair_pct']:5.1f}%, CI={r['fair_wilson_95ci']}) "
                f"C={r['conflict_passed']:2d}/20 NC={r['non_conflict_passed']:2d}/10 "
                f"F1/F2={r['f1_passed']}/{r['f2_passed']} head_id={r['head_identical']:2d} "
                f"med_wall={r['median_wall_s']:6.1f}s med_steps={r['median_steps']:5.1f} "
                f"in={r['total_input_M']:6.2f}M out={r['total_output_M']:4.2f}M TO={r['agent_timeouts']}"
            )
        for k, v in s4a["tests"].items():
            if "n10" in v:
                print(f"    {k:44s}: n11={v['n11']:2d} n10={v['n10']:2d} n01={v['n01']:2d} n00={v['n00']:2d} McNemar p={v['p']:.4f} repo_perm p={v['repo_exact_perm_p']:.4f}")
            else:
                print(f"    {k:44s}: med={v['median_diff']:+6.1f} mean={v['mean_diff']:+6.1f} lower={v['lower_count']}/30 perm p={v['paired_perm_p']:.4f}")

    if s4b:
        print(f"\n--- STAGE 4b: Real N=3 Live LLM CooperBench Pilot ({s4b['n_runs']} runs) ---")
        for arm, r in s4b["arms"].items():
            print(
                f"  {arm:12s}: all3={r['all_3_passed']}/{r['n_tasks']} feat={r['total_features_passed']}/{r['total_features']} "
                f"head3={r['head_identical_3way']}/{r['n_tasks']} clean3={r['merge_clean_3way']}/{r['n_tasks']} "
                f"med_wall={r['median_wall_s']}s med_steps={r['median_steps']} out={r['total_output_M']}M"
            )

    if s4c:
        print("\n--- STAGE 4c: Server SIGKILL+WAL, N=3 Protocol Chain/Crash, Security (Local) ---")
        print(f"  Server SIGKILL+WAL: {s4c['server_sigkill_wal']['all_passed']}/{s4c['server_sigkill_wal']['n']}, ready p50={s4c['server_sigkill_wal']['restart_ready_p50_ms']}ms, wakeup p50={s4c['server_sigkill_wal']['post_restart_wakeup_p50_ms']}ms")
        print(f"  N=3 Healthy Chain : {s4c['n3_healthy_chain']['all_passed']}/{s4c['n3_healthy_chain']['n']}, chain p50={s4c['n3_healthy_chain']['chain_duration_p50_ms']}ms")
        print(f"  N=3 Middle Crash  : {s4c['n3_middle_crash_takeover']['all_passed']}/{s4c['n3_middle_crash_takeover']['n']}, wakeup p50={s4c['n3_middle_crash_takeover']['post_expiry_wakeup_p50_ms']}ms, fenced={s4c['n3_middle_crash_takeover']['stale_write_fenced_409']}/10")
        print(f"  Security Isolation: {sum(1 for v in s4c['security_isolation'].values() if v)}/{len(s4c['security_isolation'])} pass")

    print("\n--- STAGE 2a: Real Transatlantic GCP WAN (us-east1-b <-> europe-west4-a, N=8 conflict) ---")
    print(f"  Probes: {s2a['probes']}")
    print(f"  WAN pass={s2a['wan_passed']}/8 ({s2a['wan_pct']}%, med_wall={s2a['wan_median_wall_s']}s, head_id={s2a['wan_head_identical']}/8) "
          f"vs Loopback same-8 pass={s2a['loopback_same8_passed']}/8 ({s2a['loopback_same8_pct']}%, med_wall={s2a['loopback_same8_median_wall_s']}s, head_id={s2a['loopback_same8_head_identical']}/8)")

    print("\n--- STAGE 2b: Real SIGKILL Lease-Expiry Crash-Takeover (N=5 conflict, lease=15s) ---")
    print(f"  SIGKILL={s2b['sigkill_fired']}/5, lease_exp={s2b['lease_expired_ok']}/5, wait_rel={s2b['wait_released_ok']}/5, "
          f"zero_human={s2b['zero_human_intervention']}/5, abandoned={s2b['abandoned_events_total']}, "
          f"recovery={s2b['recovery_s_min']}-{s2b['recovery_s_max']}s (med {s2b['recovery_s_median']}s), "
          f"post_expiry_wakeup={s2b['post_expiry_wakeup_ms_min']}-{s2b['post_expiry_wakeup_ms_max']}ms, "
          f"survivor_pass={s2b['survivor_feature_passed']}/5 ({s2b['survivor_pct']}%)")

    print("\n--- STAGE 3: ParallACT v2 Docker-Isolated Full-History 3-Arm (N=20, 60 runs) ---")
    for sc, r in s3["arms"].items():
        print(
            f"  {sc:22s}: pass={r['official_passed']:2d}/20 ({r['official_pct']:5.1f}%, CI={r['wilson_95ci']}) "
            f"comple={r['complementary_passed']:2d}/10 contra={r['contradictory_passed']:2d}/10 "
            f"gm_clean={r['git_merge_clean']:2d}/20 gm_pass={r['git_merge_passed']:2d}/20 "
            f"med_wall={r['median_wall_s']:5.1f}s in={r['mean_unified_in_M']:.2f}M out={r['mean_out_K']:.1f}K"
        )
    print(f"  Seen/Unseen: {s3['seen_vs_unseen']}")
    print(f"  Token deltas: {s3['token_deltas_pct']}")
    print(f"  Isolation audit: {s3['isolation_audit']}")
    for k, v in s3["tests"].items():
        print(f"  Test {k:34s}: n11={v['n11']:2d} n10={v['n10']:2d} n01={v['n01']:2d} n00={v['n00']:2d} McNemar p={v['p']:.4f} repo_perm p={v['repo_exact_perm_p']:.4f}")

    if s5 is not None:
        print(f"\n--- STAGE 5: v2.6 Counterbalanced Confirmatory Matrix (N=30, 60 runs, clean_git={s5['clean_git_all_count']}/60, QDC={s5['qdc_hits_total']}) ---")
        for arm, r in s5["arms"].items():
            print(
                f"  {arm:22s}: remote={r['remote_passed']:2d}/30 ({r['remote_pct']:5.1f}%, tip={r['has_remote_tip']}) "
                f"native={r['native_passed']:2d}/30 (strict={r['native_strict']:2d}) "
                f"C/NC={r['remote_conflict']}/{r['remote_non_conflict']} Unseen={r['remote_unseen']}/25 "
                f"C-HId={r['c_hid']:2d}/30 (base={r['both_at_base']}) strict_deliv={r['strict_deliv']:2d}/30 "
                f"TO/Cap={r['wall_timeouts']}/{r['iter_caps']} med_wall={r['median_wall_s']:6.1f}s "
                f"in={r['total_input_M']:5.2f}M out={r['total_output_M']:4.2f}M"
            )
            print(f"    telemetry={r['telemetry']}")
        for k, v in s5["tests"].items():
            if "n10" in v:
                print(f"  Test {k:38s}: n11={v['n11']:2d} n10={v['n10']:2d} n01={v['n01']:2d} n00={v['n00']:2d} McNemar p={v['p']:.4f} repo_perm p={v['repo_exact_perm_p']:.4f} CI={v['repo_boot_95ci_pp']}")
            else:
                print(f"  Test {k:38s}: {v}")
        if s5.get("egress"):
            print(f"  Egress v26: {s5['egress']}")


if __name__ == "__main__":
    main()
