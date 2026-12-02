"""Independent re-implementation of tla/TanralAcceptProtocol.tla Next relation (BFS),
to cross-check Table 3 distinct-state counts, depth, invariants, deadlock and a WF liveness check.
Not TLC; written from the spec text line by line."""
import sys
from collections import deque

AG = ('A', 'B')
PEER = {'A': 'B', 'B': 'A'}
QS = ('passes', 'sound_catch', 'false_block', 'env_broken')
IDX = {'A': 0, 'B': 1}

# state tuple layout
F = ['state', 'epoch', 'activeEpoch', 'head', 'publishedHead', 'nextCommit', 'checkState', 'checkQuality',
     'bugFixed', 'blocks', 'resumes', 'boundCommit', 'staleWriteAccepted']


def mk(d):
    return tuple(tuple(d[k]) if isinstance(d[k], list) else d[k] for k in F)


def un(s):
    return {k: (list(v) if isinstance(v, tuple) else v) for k, v in zip(F, s)}


def run(C):
    MaxBlocks, MaxResumes = C['MaxBlocks'], C['MaxResumes']
    IsolateBroken, EnforceCap, AllowDispute = C['IsolateBroken'], C['EnforceCap'], C['AllowDispute']
    EnableLeaseExpiry, EnableFencing = C['EnableLeaseExpiry'], C['EnableFencing']

    def fails_now(d, t):
        i = IDX[t]
        q = d['checkQuality'][i]
        return d['checkState'][i] == 'active' and ((q == 'sound_catch' and not d['bugFixed'][i]) or q == 'false_block' or (q == 'env_broken' and not IsolateBroken))

    def gate(d, a):
        i = IDX[a]
        return d['checkState'][i] != 'pending' and ((not fails_now(d, a)) or (EnforceCap and d['blocks'][i] >= MaxBlocks))

    def succ(s):
        """yield (action_name, is_progress, next_state)"""
        d = un(s)
        st = d['state']
        # StartAuthoring
        for au in AG:
            t = PEER[au]
            if ((au == 'B' and st[1] == 'wait_w1' and st[0] == 'active') or (au == 'A' and st[0] == 'converge_w2' and st[1] == 'active')) and d['checkState'][IDX[t]] == 'none':
                n = un(s); n['state'][IDX[au]] = 'authoring'; n['checkState'][IDX[t]] = 'pending'
                yield ('StartAuthoring', False, mk(n))
        # SubmitCheck
        for au in AG:
            t = PEER[au]
            ret = 'wait_w1' if au == 'B' else 'converge_w2'
            if st[IDX[au]] == 'authoring' and d['checkState'][IDX[t]] == 'pending':
                for q in QS:
                    n = un(s); n['state'][IDX[au]] = ret; n['checkQuality'][IDX[t]] = q
                    n['checkState'][IDX[t]] = 'broken' if (q == 'env_broken' and IsolateBroken) else 'active'
                    yield ('SubmitCheck', True, mk(n))
        # AuthorWaitTimeout
        for t in AG:
            if st[IDX[t]] == 'active' and d['checkState'][IDX[t]] == 'pending':
                n = un(s); n['checkState'][IDX[t]] = 'timed_out'
                yield ('AuthorWaitTimeout', True, mk(n))
        # WithdrawCheck
        for au in AG:
            t = PEER[au]
            if st[IDX[au]] in ('wait_w1', 'converge_w2') and d['checkState'][IDX[t]] == 'active' and d['checkQuality'][IDX[t]] == 'false_block':
                n = un(s); n['checkState'][IDX[t]] = 'withdrawn'
                yield ('WithdrawCheck', False, mk(n))
        # SubmitBlockedAndRework
        for a in AG:
            i = IDX[a]
            if st[i] == 'active' and d['epoch'][i] == d['activeEpoch'] and fails_now(d, a) and ((not EnforceCap) or d['blocks'][i] < MaxBlocks):
                n = un(s)
                n['blocks'][i] = d['blocks'][i] + 1 if d['blocks'][i] <= MaxBlocks else d['blocks'][i]
                if d['checkQuality'][i] == 'sound_catch':
                    n['bugFixed'][i] = True
                yield ('SubmitBlockedAndRework', True, mk(n))
        # DisputeCheck
        for a in AG:
            i = IDX[a]
            if AllowDispute and st[i] == 'active' and d['checkState'][i] == 'active' and d['checkQuality'][i] == 'false_block' and d['blocks'][i] >= 1:
                n = un(s); n['checkState'][i] = 'disputed'
                yield ('DisputeCheck', False, mk(n))
        # FinishUpstreamA
        if st[0] == 'active' and d['epoch'][0] == d['activeEpoch'] and gate(d, 'A'):
            c = d['nextCommit']
            cs = d['checkState'][0]
            newCS = ('cap_released' if fails_now(d, 'A') else 'passed') if cs == 'active' else cs
            n = un(s)
            n['head'][0] = c; n['publishedHead'] = c; n['nextCommit'] = c + 1; n['checkState'][0] = newCS
            n['boundCommit'][0] = 0 if newCS in ('none', 'timed_out') else c
            if st[1] in ('wait_w1', 'authoring'):
                n['state'][0] = 'converge_w2'; n['state'][1] = 'active'
                n['epoch'][1] = d['activeEpoch'] + 1; n['activeEpoch'] = d['activeEpoch'] + 1
            else:
                n['state'][0] = 'done'
            yield ('FinishUpstreamA', True, mk(n))
        # FinishDownstreamB
        if st[1] == 'active' and d['epoch'][1] == d['activeEpoch'] and gate(d, 'B'):
            c = d['nextCommit']
            cs = d['checkState'][1]
            newCS = ('cap_released' if fails_now(d, 'B') else 'passed') if cs == 'active' else cs
            n = un(s)
            n['head'][1] = c; n['publishedHead'] = c; n['nextCommit'] = c + 1; n['checkState'][1] = newCS
            n['boundCommit'][1] = 0 if newCS in ('none', 'timed_out') else c
            n['state'][1] = 'done'
            yield ('FinishDownstreamB', True, mk(n))
        # ConvergeUpstreamA
        if st[0] in ('converge_w2', 'authoring') and st[1] in ('done', 'lease_expired'):
            n = un(s)
            n['state'][0] = 'done'; n['head'][0] = d['publishedHead']
            n['boundCommit'][0] = d['publishedHead'] if (d['checkState'][0] not in ('none', 'timed_out') or d['checkState'][1] not in ('none', 'timed_out')) else 0
            yield ('ConvergeUpstreamA', True, mk(n))
        # CrashAgent
        for a in AG:
            if st[IDX[a]] in ('active', 'authoring'):
                n = un(s); n['state'][IDX[a]] = 'crashed'
                yield ('CrashAgent', False, mk(n))
        # ExpireLease
        for a in AG:
            if EnableLeaseExpiry and st[IDX[a]] == 'crashed':
                n = un(s)
                if a == 'A' and st[1] in ('wait_w1', 'authoring'):
                    n['state'][0] = 'lease_expired'; n['state'][1] = 'active'
                    n['epoch'][1] = d['activeEpoch'] + 1; n['activeEpoch'] = d['activeEpoch'] + 1
                else:
                    n['state'][IDX[a]] = 'lease_expired'
                yield ('ExpireLease', True, mk(n))
        # ResumeExpired
        for a in AG:
            i = IDX[a]
            if st[i] == 'lease_expired' and d['resumes'][i] < MaxResumes and st[IDX[PEER[a]]] in ('done', 'lease_expired'):
                n = un(s)
                n['state'][i] = 'active'; n['epoch'][i] = d['activeEpoch'] + 1; n['activeEpoch'] = d['activeEpoch'] + 1
                n['head'][i] = d['publishedHead']; n['resumes'][i] = d['resumes'][i] + 1
                yield ('ResumeExpired', False, mk(n))
        # StaleLeaderLateCommit
        if st[0] == 'lease_expired' and st[1] in ('active', 'done') and d['epoch'][0] < d['activeEpoch'] and not d['staleWriteAccepted']:
            if EnableFencing:
                yield ('StaleLeaderLateCommit', False, s)
            else:
                n = un(s); n['staleWriteAccepted'] = True
                yield ('StaleLeaderLateCommit', False, mk(n))
        # terminal stutter
        if all(x in ('done', 'lease_expired') for x in st):
            yield ('TerminalStutter', False, s)

    def terminal(s):
        return all(x in ('done', 'lease_expired') for x in un(s)['state'])

    def invariants(s):
        d = un(s); st = d['state']; bad = []
        if st[0] == 'active' and st[1] == 'active': bad.append('SafetyNoConcurrentWrite')
        if d['staleWriteAccepted']: bad.append('SafetyStaleWriteRejected')
        if st[0] == 'done' and st[1] == 'done' and d['resumes'][0] == 0 and d['resumes'][1] == 0:
            if not (d['head'][0] == d['head'][1] and d['head'][0] == d['publishedHead'] and d['publishedHead'] > 0): bad.append('SafetyNormalConvergence')
        if st[0] == 'done' and st[1] == 'done':
            if not (d['head'][0] > 0 and d['head'][1] > 0 and (d['head'][0] == d['publishedHead'] or d['head'][1] == d['publishedHead'])): bad.append('SafetyMonotonicAncestry')
        for i in (0, 1):
            if st[i] == 'done' and d['boundCommit'][i] != 0 and d['boundCommit'][i] != d['head'][i]: bad.append('SafetyEvidenceBinding')
        if EnforceCap and any(b > MaxBlocks for b in d['blocks']): bad.append('SafetyBoundedBlocks')
        for i in (0, 1):
            if d['checkQuality'][i] == 'env_broken' and d['blocks'][i] != 0: bad.append('SafetyBrokenNeverBlocks')
        if C.get('CheckStrongConvergence') and st[0] == 'done' and st[1] == 'done' and d['head'][0] != d['head'][1]:
            bad.append('SafetyStrongConvergence')
        return bad

    init = mk({'state': ['active', 'wait_w1'], 'epoch': [1, 0], 'activeEpoch': 1, 'head': [0, 0], 'publishedHead': 0, 'nextCommit': 1,
               'checkState': ['none', 'none'], 'checkQuality': ['none', 'none'], 'bugFixed': [False, False], 'blocks': [0, 0],
               'resumes': [0, 0], 'boundCommit': [0, 0], 'staleWriteAccepted': False})
    level = {init: 1}; parent = {init: None}; q = deque([init]); generated = 1
    edges = {}; first_viol = {}; deadlocks = []
    while q:
        s = q.popleft()
        out = list(succ(s)); generated += len(out)
        edges[s] = out
        if not out: deadlocks.append(s)
        for b in invariants(s):
            first_viol.setdefault(b, s)
        for (_, _, t) in out:
            if t not in level:
                level[t] = level[s] + 1; parent[t] = (s, _); q.append(t)
    depth = max(level.values())

    def trace_len(s):
        n = 0
        while s is not None:
            n += 1; p = parent[s]; s = p[0] if p else None
        return n

    # WF liveness check: stuck states = non-terminal states with no vars-changing progress step enabled
    stuck = [s for s, out in edges.items() if not terminal(s) and not any(p and t != s for (_, p, t) in out)]
    # non-trivial SCCs among non-terminal states via changing edges (Tarjan, iterative)
    nodes = [s for s in edges if not terminal(s)]
    nodeset = set(nodes)
    adj = {s: [t for (_, _, t) in edges[s] if t != s and t in nodeset] for s in nodes}
    index = {}; low = {}; onst = set(); stack = []; idx = 0; sccs = []
    for v in nodes:
        if v in index: continue
        work = [(v, 0)]; index[v] = low[v] = idx; idx += 1; stack.append(v); onst.add(v)
        while work:
            u, i = work[-1]
            if i < len(adj[u]):
                work[-1] = (u, i + 1); w = adj[u][i]
                if w not in index:
                    index[w] = low[w] = idx; idx += 1; stack.append(w); onst.add(w); work.append((w, 0))
                elif w in onst:
                    low[u] = min(low[u], index[w])
            else:
                work.pop()
                if work: low[work[-1][0]] = min(low[work[-1][0]], low[u])
                if low[u] == index[u]:
                    comp = []
                    while True:
                        w = stack.pop(); onst.discard(w); comp.append(w)
                        if w == u: break
                    if len(comp) > 1: sccs.append(comp)
    res = dict(distinct=len(level), generated=generated, depth=depth, deadlocks=len(deadlocks),
               violations={k: trace_len(v) for k, v in first_viol.items()}, stuck_states=len(stuck),
               stuck_min_trace=min((trace_len(s) for s in stuck), default=None), nontrivial_nonterminal_sccs=len(sccs))
    if deadlocks: res['deadlock_min_trace'] = min(trace_len(s) for s in deadlocks)
    return res


BASE = dict(MaxBlocks=2, MaxResumes=1, IsolateBroken=True, EnforceCap=True, AllowDispute=True, EnableLeaseExpiry=True, EnableFencing=True)
CFGS = {
    'FullProtocol': dict(BASE),
    'FullProtocol_K3': dict(BASE, MaxBlocks=3),
    'StrongConvergenceCounterexample': dict(BASE, CheckStrongConvergence=True),
    'Ablation1_NoBrokenIso': dict(BASE, IsolateBroken=False),
    'Ablation2_DisputeWithoutCap': dict(BASE, MaxResumes=0, EnforceCap=False),
    'Ablation3_NoLeaseExpiry': dict(BASE, MaxResumes=0, EnableLeaseExpiry=False),
    'Ablation4_NoFencing': dict(BASE, MaxResumes=0, EnableFencing=False),
    # sensitivity: what the paper's Table-3 caption claims (MaxResumes=1 for all rows)
    'Ablation2_with_MaxResumes1': dict(BASE, EnforceCap=False),
    'Ablation3_with_MaxResumes1': dict(BASE, EnableLeaseExpiry=False),
    'Ablation4_with_MaxResumes1': dict(BASE, EnableFencing=False),
}
for name, c in CFGS.items():
    print(name, run(c))
