#!/usr/bin/env python3
"""Offline server-log invariant auditor across ALL archived Tanral 2.5.2 (offline) snapshots.

Audits all 269 concrete `tanral_snapshot.json` event timelines across all 11 archived
self-hosted cohorts (3,920 server events) against state-level invariants derived from
`tla/TanralCoreProtocol.tla`:
  1. Monotonic project revision across ordered server events
  2. Acyclic wait-for order: every `start_wait`, `wait_need`, and `gate_partner_open`
     edge u -> v satisfies seq[v] < seq[u]
  3. FinishConverge commit consistency: every `converged` event pulling delivered peer(s)
     records the exact matching commit SHA of its pulled peer(s)
  4. No post-expiry/post-abandonment writes recorded in archived server logs (note: the 5
     `lease_expired` events in archived LLM runs stem from SIGKILLed containers, so active
     stale-write fencing is exercised separately in the local SIGSTOP/SIGCONT and N=3
     crash-fencing suites rather than by these 5 dead-process logs).

Note: This script audits concrete server event logs against state-level invariants; it is
NOT a full TLA+ state-machine Next-relation trace replay.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / "experiments" / "runs"


def audit_all() -> dict:
    snaps = sorted(RUNS.rglob("tanral_snapshot.json"))

    total_events = 0
    rev_violations = 0
    sw_edges = wn_edges = po_edges = 0
    acyclic_violations = 0
    post_close_write_violations = 0
    lease_expired_tasks = 0
    pf_enforced = po_enforced = 0
    conv_total = conv_with_pulled = conv_sha_match = conv_no_pulled = 0
    by_cohort: dict[str, int] = {}

    for sp in snaps:
        cohort = sp.relative_to(RUNS).parts[0]
        if cohort.startswith("phase2_dryrun"):
            continue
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
                    post_close_write_violations += 1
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

    return {
        "snapshots_audited": sum(by_cohort.values()),
        "cohorts_count": len(by_cohort),
        "by_cohort": dict(sorted(by_cohort.items())),
        "total_events": total_events,
        "monotonic_revision_violations": rev_violations,
        "wait_for_edges_checked": sw_edges + wn_edges + po_edges,
        "wait_for_breakdown": {
            "start_wait": sw_edges,
            "wait_need": wn_edges,
            "gate_partner_open": po_edges,
        },
        "acyclic_wait_for_violations": acyclic_violations,
        "post_close_write_violations": post_close_write_violations,
        "lease_expired_tasks_in_logs": lease_expired_tasks,
        "gate_pull_first_enforced": pf_enforced,
        "gate_partner_open_enforced": po_enforced,
        "converged_events_total": conv_total,
        "converged_with_delivered_peers": conv_with_pulled,
        "converged_commit_sha_matches": conv_sha_match,
        "converged_after_peer_abandoned_or_expired": conv_no_pulled,
    }


def main() -> None:
    s = audit_all()
    print(json.dumps(s, indent=2))
    assert s["snapshots_audited"] == 269, f"Expected 269 snapshots, got {s['snapshots_audited']}"
    assert s["cohorts_count"] == 11, f"Expected 11 cohorts, got {s['cohorts_count']}"
    assert s["total_events"] == 3920, f"Expected 3,920 events, got {s['total_events']}"
    assert s["monotonic_revision_violations"] == 0
    assert s["wait_for_edges_checked"] == 481 and s["acyclic_wait_for_violations"] == 0
    assert s["post_close_write_violations"] == 0
    assert s["converged_with_delivered_peers"] == 157 and s["converged_commit_sha_matches"] == 157
    print(
        "PASS: All 269 archived Tanral 2.5.2 (offline) server snapshots "
        "(11 cohorts, 3,920 events, 481 wait-for edges, 157/157 delivered convergences) "
        "satisfy all audited state-level invariants with 0 violations."
    )


if __name__ == "__main__":
    main()
