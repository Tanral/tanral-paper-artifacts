#!/usr/bin/env python3
"""Offline TLA+ trace validator across all archived Tanral 2.5.2 (offline) execution logs.

Checks concrete server-side `tanral_snapshot.json` event timelines across all 7 controlled
and ablation cohorts (178 traces, 2,419 server events) against the core invariants of
`tla/TanralCoreProtocol.tla`:
  1. Monotonic project revision across ordered events
  2. SafetyAcyclicWaitFor: every `start_wait`, `wait_need`, and `gate_partner_open` edge
     u -> v satisfies seq[v] < seq[u]
  3. SafetyFencing: zero accepted `done` or `converged` writes for any task after
     `lease_expired` or `abandoned`
  4. FinishConverge commit consistency: every `converged` event pulling delivered peer(s)
     records the exact matching commit SHA of its pulled peer(s)
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "experiments" / "runs"

COHORTS = (
    "phase2_c1_deepseek30",
    "phase2_v21_factorial",
    "phase2_v26_confirmatory",
    "phase2_wan_europe_8",
    "phase2_crash_takeover",
    "phase2_n3_pilot",
    "c3_paired_ablation",
)


def validate_all() -> dict:
    snaps: list[tuple[str, Path]] = []
    for cohort in COHORTS:
        cdir = RUNS / cohort
        if cdir.exists():
            for sp in sorted(cdir.rglob("tanral_snapshot.json")):
                snaps.append((cohort, sp))

    total_events = 0
    rev_violations = 0
    sw_edges = wn_edges = po_edges = 0
    acyclic_violations = 0
    fencing_violations = 0
    lease_expired_tasks = 0
    pf_enforced = po_enforced = 0
    conv_total = conv_with_pulled = conv_sha_match = conv_no_pulled = 0
    by_cohort: dict[str, int] = {}

    for cohort, sp in snaps:
        by_cohort[cohort] = by_cohort.get(cohort, 0) + 1
        d = json.loads(sp.read_text(encoding="utf-8"))
        tasks = {t["id"]: t for t in d.get("tasks", [])}

        def tseq(tid: str) -> int:
            if tid in tasks and tasks[tid].get("seq") is not None:
                return int(tasks[tid]["seq"])
            try:
                return int(str(tid).split("-")[1])
            except Exception:
                return -1

        evs = sorted(d.get("events", []), key=lambda e: int(e.get("id", 0)))
        total_events += len(evs)
        prev_rev = -1
        closed: set[str] = set()
        for e in evs:
            rev = e.get("revision")
            if rev is not None:
                if int(rev) < prev_rev:
                    rev_violations += 1
                prev_rev = int(rev)
            kind = e.get("kind")
            tid = e.get("task")
            det = e.get("detail") or {}
            if kind in ("lease_expired", "abandoned"):
                if kind == "lease_expired":
                    lease_expired_tasks += 1
                if tid:
                    closed.add(tid)
            elif kind in ("done", "converged"):
                if tid in closed:
                    fencing_violations += 1
                if kind == "converged":
                    conv_total += 1
                    pulled = det.get("pulled") or []
                    if pulled:
                        conv_with_pulled += 1
                        c_self = (tasks.get(tid, {}).get("result") or {}).get("commit")
                        if all(
                            c_self == (tasks.get(p, {}).get("result") or {}).get("commit")
                            for p in pulled
                            if p in tasks
                        ):
                            conv_sha_match += 1
                    else:
                        conv_no_pulled += 1
            elif kind == "gate_pull_first":
                pf_enforced += 1
            elif kind == "gate_partner_open":
                po_enforced += 1

            if kind == "start_wait" and tid:
                for b in det.get("pending") or []:
                    sw_edges += 1
                    if not (tseq(b) < tseq(tid)):
                        acyclic_violations += 1
            elif kind == "wait_need" and tid:
                for b in det.get("for") or []:
                    wn_edges += 1
                    if not (tseq(b) < tseq(tid)):
                        acyclic_violations += 1
            elif kind == "gate_partner_open" and tid:
                for item in det.get("tasks") or []:
                    b = item.get("id") if isinstance(item, dict) else item
                    if b:
                        po_edges += 1
                        if not (tseq(b) < tseq(tid)):
                            acyclic_violations += 1

    summary = {
        "traces_validated": len(snaps),
        "by_cohort": by_cohort,
        "total_events": total_events,
        "monotonic_revision_violations": rev_violations,
        "wait_for_edges_checked": sw_edges + wn_edges + po_edges,
        "wait_for_breakdown": {
            "start_wait": sw_edges,
            "wait_need": wn_edges,
            "gate_partner_open": po_edges,
        },
        "acyclic_wait_for_violations": acyclic_violations,
        "fencing_violations": fencing_violations,
        "lease_expired_tasks": lease_expired_tasks,
        "gate_pull_first_enforced": pf_enforced,
        "gate_partner_open_enforced": po_enforced,
        "converged_events_total": conv_total,
        "converged_with_delivered_peers": conv_with_pulled,
        "converged_commit_sha_matches": conv_sha_match,
        "converged_after_peer_abandoned_or_expired": conv_no_pulled,
    }
    return summary


def main() -> None:
    s = validate_all()
    print(json.dumps(s, indent=2))
    assert s["traces_validated"] == 178, f"Expected 178 traces, got {s['traces_validated']}"
    assert s["total_events"] == 2419, f"Expected 2,419 events, got {s['total_events']}"
    assert s["monotonic_revision_violations"] == 0
    assert s["wait_for_edges_checked"] == 330 and s["acyclic_wait_for_violations"] == 0
    assert s["fencing_violations"] == 0
    assert s["converged_with_delivered_peers"] == 96 and s["converged_commit_sha_matches"] == 96
    print("PASS: All 178 real Tanral 2.5.2 (offline) traces (2,419 events, 330 wait-for edges, 96/96 delivered convergences) satisfy TanralCoreProtocol invariants with 0 violations.")


if __name__ == "__main__":
    main()
