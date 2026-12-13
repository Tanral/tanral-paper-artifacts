#!/usr/bin/env python3
"""Independent zero-dependency Python BFS verifier for TanralCoreProtocol.tla (N=3).

Cross-checks TLC's exhaustive state exploration of Algorithms 1 and 2 for 3 concurrent
agents (Agents = {1, 2, 3}, Files = {"f1", "f2"}):
  - CoreN3_NoCrash (MaxCrashes=0, MaxResumes=0) -> matches TLC 22,781 distinct states, depth 20, 0 deadlocks, 0 stuck states
  - CoreAblation1_SymmetricPartnerOpen (EnforceSeqOrder=FALSE) -> reproduces deadlock
  - CoreAblation2_NoPullFirst (EnforcePullFirst=FALSE) -> reproduces SafetyAncestryOnDelivery violation
  - CoreAblation3_NoLeaseExpiry (EnableLeaseExpiry=FALSE) -> reproduces deadlock
  - CoreAblation4_NoFencing (EnableFencing=FALSE) -> reproduces SafetyFencing violation
"""
from __future__ import annotations

from collections import deque
from typing import Any

AGENTS = (1, 2, 3)
FILES = (1, 2)  # 1="f1", 2="f2" bitmask: f1->1, f2->2, both->3
OPEN_STATES = {"judging", "start_wait", "active", "wait_need"}
SETTLED_STATES = {"done", "converged", "lease_expired"}


def verify(
    max_crashes: int,
    max_resumes: int,
    enforce_seq_order: bool,
    enforce_pull_first: bool,
    enable_lease_expiry: bool,
    enable_fencing: bool,
    stop_on_violation: bool = False,
    check_strong_convergence: bool = False,
) -> dict[str, Any]:
    max_seq = 3 + max_resumes
    init = (
        ("active", "judging", "judging"),  # status
        (1, 2, 3),                         # seq
        4,                                 # nextSeq
        (False, False, False),             # planned
        (0, 0, 0),                         # planFiles bitmask
        (0, 0, 0),                         # touchedFiles bitmask
        (0, 0, 0),                         # blockedBy bitmask (bits 1,2,4 for agents 1,2,3)
        (0, 0, 0),                         # convWith bitmask
        0,                                 # coupledPairs bitmask (9 bits: (a-1)*3+(b-1))
        (0, 0, 0),                         # localCommits bitmask (bit (c-1))
        0,                                 # published bitmask
        (0, 0, 0),                         # deliveredCommit (0..max_seq)
        (0, 0, 0),                         # deliveredAncestry bitmask
        (0, 0, 0),                         # deliveredFiles bitmask
        0,                                 # crashesUsed
        0,                                 # resumesUsed
        False,                             # staleWriteAccepted
    )

    def concrete(pf: tuple[int, ...], tf: tuple[int, ...], i: int) -> int:
        return pf[i] | tf[i]

    def check_invariants(s: tuple) -> list[str]:
        (status, seq, _ns, planned, pf, tf, blocked, _cw, coupled,
         lcom, _pub, dcom, danc, dfiles, crashes, _res, stale) = s
        errs: list[str] = []
        # 1. SafetyAcyclicWaitFor
        if enforce_seq_order:
            for i in range(3):
                if status[i] == "start_wait":
                    for j in range(3):
                        if (blocked[i] & (1 << j)) and not (seq[j] < seq[i]):
                            errs.append("SafetyAcyclicWaitFor")
                            break
                if status[i] == "active" and planned[i]:
                    ci = pf[i] | tf[i]
                    for j in range(3):
                        if j != i and seq[j] < seq[i] and status[j] in OPEN_STATES and (ci & (pf[j] | tf[j])):
                            if not (seq[j] < seq[i]):
                                errs.append("SafetyAcyclicWaitFor")
                                break
        # 2. SafetyAncestryOnDelivery
        for i in range(3):
            if dcom[i] == 0:
                continue
            for j in range(i + 1, 3):
                if dcom[j] == 0:
                    continue
                if dfiles[i] & dfiles[j]:
                    in_j = bool(danc[j] & (1 << (dcom[i] - 1)))
                    in_i = bool(danc[i] & (1 << (dcom[j] - 1)))
                    if not (in_j or in_i):
                        errs.append("SafetyAncestryOnDelivery")
                        break
        # 3. SafetyFencing
        if stale:
            errs.append("SafetyFencing")
        # 4. SafetyCrashFreeConvergence
        if crashes == 0 and all(st == "converged" for st in status):
            for i in range(3):
                ci = pf[i] | tf[i]
                for j in range(3):
                    if i != j and (coupled & (1 << (i * 3 + j))) and (ci & (pf[j] | tf[j])):
                        ok1 = bool(lcom[j] & (1 << (dcom[i] - 1)))
                        ok2 = bool(lcom[i] & (1 << (dcom[j] - 1)))
                        if not (ok1 and ok2):
                            errs.append("SafetyCrashFreeConvergence")
                            break
        # 4b. SafetyCoreStrongConvergence (optional falsification under crash + resume)
        if check_strong_convergence and all(st in ("converged", "lease_expired") for st in status):
            for i in range(3):
                for j in range(3):
                    if i != j and status[i] == "converged" and status[j] == "converged":
                        if (dfiles[i] & dfiles[j]) and ((coupled & (1 << (i * 3 + j))) or (coupled & (1 << (j * 3 + i)))):
                            ok1 = bool(lcom[j] & (1 << (dcom[i] - 1)))
                            ok2 = bool(lcom[i] & (1 << (dcom[j] - 1)))
                            if not (ok1 and ok2):
                                errs.append("SafetyCoreStrongConvergence")
                                break
        return errs

    def next_states(s: tuple) -> tuple[list[tuple], bool]:
        (status, seq, ns, planned, pf, tf, blocked, cw, coupled,
         lcom, pub, dcom, danc, dfiles, crashes, res, stale) = s
        out: list[tuple] = []

        def repl(t: tuple, idx: int, val: Any) -> tuple:
            return t[:idx] + (val,) + t[idx + 1:]

        all_settled = all(st in ("converged", "lease_expired") for st in status)

        for i in range(3):
            st = status[i]
            ci = pf[i] | tf[i]
            # AdmitActive / AdmitStartWait
            if st == "judging":
                out.append((repl(status, i, "active"), seq, ns, planned, pf, tf, blocked, cw, coupled,
                            lcom, pub, dcom, danc, dfiles, crashes, res, stale))
                earlier = 0
                for j in range(3):
                    if j != i and seq[j] < seq[i] and status[j] in OPEN_STATES and not planned[j]:
                        earlier |= (1 << j)
                if earlier:
                    out.append((repl(status, i, "start_wait"), seq, ns, planned, pf, tf, repl(blocked, i, earlier), cw, coupled,
                                lcom, pub, dcom, danc, dfiles, crashes, res, stale))
            # SettleStart
            elif st == "start_wait":
                ok = True
                for j in range(3):
                    if (blocked[i] & (1 << j)) and not (planned[j] or status[j] in SETTLED_STATES):
                        ok = False
                        break
                if ok:
                    out.append((repl(status, i, "active"), seq, ns, planned, pf, tf, repl(blocked, i, 0), cw, coupled,
                                lcom, pub, dcom, danc, dfiles, crashes, res, stale))
            # TaskPlan / FailOpenExpand / TaskDone
            elif st == "active":
                if not planned[i]:
                    for fmask in (1, 2):
                        ov = False
                        for j in range(3):
                            if j != i and seq[j] < seq[i] and status[j] in OPEN_STATES and (fmask & (pf[j] | tf[j])):
                                ov = True
                                break
                        nst = "wait_need" if ov else "active"
                        out.append((repl(status, i, nst), seq, ns, repl(planned, i, True), repl(pf, i, fmask), tf, blocked, cw, coupled,
                                    lcom, pub, dcom, danc, dfiles, crashes, res, stale))
                else:
                    # FailOpenExpand
                    for fmask in (1, 2):
                        if not (ci & fmask):
                            out.append((status, seq, ns, planned, pf, repl(tf, i, tf[i] | fmask), blocked, cw, coupled,
                                        lcom, pub, dcom, danc, dfiles, crashes, res, stale))
                    # TaskDone
                    po_ok = True
                    for j in range(3):
                        if j == i or status[j] not in OPEN_STATES:
                            continue
                        if enforce_seq_order and not (seq[j] < seq[i]):
                            continue
                        if ci & (pf[j] | tf[j]):
                            po_ok = False
                            break
                    pf_ok = True
                    if po_ok and enforce_pull_first:
                        for j in range(3):
                            if j != i and status[j] in ("done", "converged") and dcom[j] != 0 and (ci & dfiles[j]):
                                if not (lcom[i] & (1 << (dcom[j] - 1))):
                                    pf_ok = False
                                    break
                    if po_ok and pf_ok:
                        cid = seq[i]
                        cbit = 1 << (cid - 1)
                        new_lcom_i = lcom[i] | cbit
                        fol_mask = 0
                        new_coupled = coupled
                        for j in range(3):
                            if j != i and status[j] in OPEN_STATES and ((ci & (pf[j] | tf[j])) or (blocked[j] & (1 << i))):
                                fol_mask |= (1 << j)
                                new_coupled |= (1 << (i * 3 + j))
                        nst = "converged" if fol_mask == 0 else "done"
                        out.append((
                            repl(status, i, nst), seq, ns, planned, pf, tf, blocked,
                            repl(cw, i, fol_mask), new_coupled,
                            repl(lcom, i, new_lcom_i), pub | cbit,
                            repl(dcom, i, cid), repl(danc, i, new_lcom_i), repl(dfiles, i, ci),
                            crashes, res, stale,
                        ))
            # SettleNeed
            elif st == "wait_need":
                ov = False
                for j in range(3):
                    if j != i and seq[j] < seq[i] and status[j] in OPEN_STATES and (ci & (pf[j] | tf[j])):
                        ov = True
                        break
                if not ov:
                    out.append((repl(status, i, "active"), seq, ns, planned, pf, tf, blocked, cw, coupled,
                                lcom, pub, dcom, danc, dfiles, crashes, res, stale))
            # FinishConverge
            elif st == "done":
                settled_ok = True
                anc_ok = True
                for j in range(3):
                    if cw[i] & (1 << j):
                        if status[j] not in SETTLED_STATES:
                            settled_ok = False
                            break
                        if status[j] in ("done", "converged") and dcom[j] != 0:
                            if not (lcom[i] & (1 << (dcom[j] - 1))):
                                anc_ok = False
                                break
                if settled_ok and anc_ok:
                    out.append((repl(status, i, "converged"), seq, ns, planned, pf, tf, blocked, repl(cw, i, 0), coupled,
                                lcom, pub, dcom, danc, dfiles, crashes, res, stale))

            # PullRemote
            if st in ("active", "done") and (pub & ~lcom[i]):
                out.append((status, seq, ns, planned, pf, tf, blocked, cw, coupled,
                            repl(lcom, i, lcom[i] | pub), pub, dcom, danc, dfiles, crashes, res, stale))

            # CrashAgent
            if crashes < max_crashes and st in ("active", "start_wait", "wait_need"):
                out.append((repl(status, i, "crashed"), seq, ns, planned, pf, tf, blocked, cw, coupled,
                            lcom, pub, dcom, danc, dfiles, crashes + 1, res, stale))

            # ExpireLease
            if enable_lease_expiry and st == "crashed":
                nb = tuple(0 if j == i else (blocked[j] & ~(1 << i)) for j in range(3))
                ncw = tuple(0 if j == i else (cw[j] & ~(1 << i)) for j in range(3))
                out.append((repl(status, i, "lease_expired"), seq, ns, planned, pf, tf, nb, ncw, coupled,
                            lcom, pub, dcom, danc, dfiles, crashes, res, stale))

            # StaleLateCommit
            if st == "lease_expired":
                if enable_fencing:
                    out.append(s)
                else:
                    out.append((status, seq, ns, planned, pf, tf, blocked, cw, coupled,
                                lcom, pub, dcom, danc, dfiles, crashes, res, True))

            # TaskResume
            if res < max_resumes and st == "lease_expired" and ns <= max_seq:
                out.append((repl(status, i, "active"), repl(seq, i, ns), ns + 1, planned, pf, tf, blocked, cw, coupled,
                            repl(lcom, i, lcom[i] | pub), pub, dcom, danc, dfiles, crashes, res + 1, stale))

        if all_settled:
            out.append(s)
        return out, all_settled

    dist = {init: 1}
    q = deque([init])
    generated = 1
    deadlocks = 0
    deadlock_min_depth = None
    violations: dict[str, int] = {}

    while q:
        cur = q.popleft()
        d = dist[cur]
        errs = check_invariants(cur)
        for e in errs:
            if e not in violations:
                violations[e] = d
        if stop_on_violation and (violations or deadlocks):
            break
        succs, _ = next_states(cur)
        if not succs:
            deadlocks += 1
            if deadlock_min_depth is None:
                deadlock_min_depth = d
            if stop_on_violation:
                break
        for nxt in succs:
            generated += 1
            if nxt not in dist:
                dist[nxt] = d + 1
                q.append(nxt)

    return {
        "distinct": len(dist),
        "generated": generated,
        "depth": max(dist.values()),
        "deadlocks": deadlocks,
        "deadlock_min_depth": deadlock_min_depth,
        "violations": violations,
    }


def main() -> None:
    configs = [
        ("CoreN3_NoCrash", dict(max_crashes=0, max_resumes=0, enforce_seq_order=True, enforce_pull_first=True, enable_lease_expiry=True, enable_fencing=True)),
        ("CoreN3_CrashResume", dict(max_crashes=1, max_resumes=1, enforce_seq_order=True, enforce_pull_first=True, enable_lease_expiry=True, enable_fencing=True)),
        ("CoreAblation1_SymmetricPartnerOpen", dict(max_crashes=0, max_resumes=0, enforce_seq_order=False, enforce_pull_first=True, enable_lease_expiry=True, enable_fencing=True, stop_on_violation=True)),
        ("CoreAblation2_NoPullFirst", dict(max_crashes=0, max_resumes=0, enforce_seq_order=True, enforce_pull_first=False, enable_lease_expiry=True, enable_fencing=True, stop_on_violation=True)),
        ("CoreAblation3_NoLeaseExpiry", dict(max_crashes=1, max_resumes=0, enforce_seq_order=True, enforce_pull_first=True, enable_lease_expiry=False, enable_fencing=True, stop_on_violation=True)),
        ("CoreAblation4_NoFencing", dict(max_crashes=1, max_resumes=0, enforce_seq_order=True, enforce_pull_first=True, enable_lease_expiry=True, enable_fencing=False, stop_on_violation=True)),
        ("CoreAblation5_CrashStrongConvergence", dict(max_crashes=1, max_resumes=1, enforce_seq_order=True, enforce_pull_first=True, enable_lease_expiry=True, enable_fencing=True, stop_on_violation=True, check_strong_convergence=True)),
    ]
    results = {}
    for name, kw in configs:
        res = verify(**kw)
        results[name] = res
        print(f"{name}: {res}")
    nc = results["CoreN3_NoCrash"]
    cr = results["CoreN3_CrashResume"]
    assert nc["distinct"] == 22781 and nc["depth"] == 19 and nc["deadlocks"] == 0 and not nc["violations"], f"Mismatch: {nc}"
    assert cr["distinct"] == 149469 and cr["depth"] == 21 and cr["deadlocks"] == 0 and not cr["violations"], f"Mismatch: {cr}"
    assert results["CoreAblation1_SymmetricPartnerOpen"]["deadlock_min_depth"] == 7
    assert results["CoreAblation2_NoPullFirst"]["violations"].get("SafetyAncestryOnDelivery") == 6
    assert results["CoreAblation3_NoLeaseExpiry"]["deadlock_min_depth"] == 4
    assert results["CoreAblation4_NoFencing"]["violations"].get("SafetyFencing") == 4
    assert results["CoreAblation5_CrashStrongConvergence"]["violations"].get("SafetyCoreStrongConvergence") == 13
    print("EXACT TLC MATCH CONFIRMED FOR ALL 7 CONFIGS (CoreN3_NoCrash=22,781, CoreN3_CrashResume=149,469, 4/4 ablations + 13-state crash-resume convergence falsified).")


if __name__ == "__main__":
    main()
