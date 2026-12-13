------------------------- MODULE TanralCoreProtocol -------------------------
(*
  Formal TLA+ specification of Tanral's deployed core coordination protocol
  (Algorithms 1 and 2 in the manuscript) for N = 3 concurrent coding agents.

  Models:
    - Monotonic sequence assignment (seq) and two-stage overlap queueing
      (Stage-1 semantic start_wait and Stage-2 deterministic path wait_need)
    - Default fail-open runtime scope expansion during active editing
    - Sequence-ordered delivery gates:
        * PARTNER_OPEN (earlier-seq open overlapping peers)
        * PULL_FIRST via client-reported Git ancestry (contains)
    - Post-delivery unidirectional HEAD convergence (converge_need -> converged)
    - Heartbeat lease expiry, generation fencing (409 TASK_NOT_OPEN), and
      TaskResume with fresh monotonic sequence numbers

  Properties checked by TLC (and independent BFS verifier):
    1. SafetyAcyclicWaitFor       : Every wait-for edge u -> v has seq[v] < seq[u] (DAG => no cycle)
    2. Deadlock freedom           : Zero deadlocks under healthy and crash+expiry executions
    3. SafetyAncestryOnDelivery   : Every delivered commit includes all prior overlapping commits
    4. SafetyFencing              : No expired stale holder's late commit is ever accepted
    5. SafetyCrashFreeConvergence : In crash-free runs, peers coupled at delivery share each other's commits
    6. LivenessAllConverged       : Crash-free weak-fairness liveness: every agent reaches "converged"
    7. LivenessTermination        : Crash-tolerant weak-fairness liveness: every agent settles
*)

EXTENDS Naturals, FiniteSets

CONSTANTS
    MaxCrashes,         \* Maximum agent crashes in a trace (0 for crash-free, 1 for crash tests)
    MaxResumes,         \* Maximum TaskResume calls in a trace (0 or 1)
    EnforceSeqOrder,    \* TRUE: PARTNER_OPEN checks only e.seq < t.seq; FALSE: symmetric check (deadlocks!)
    EnforcePullFirst,   \* TRUE: TaskDone requires overlapping delivered commits in localCommits (contains)
    EnableLeaseExpiry,  \* TRUE: crashed open tasks expire to lease_expired and unblock waiters
    EnableFencing       \* TRUE: stale writes from lease_expired/crashed tasks rejected (409 TASK_NOT_OPEN)

ASSUME MaxCrashes \in Nat /\ MaxResumes \in Nat

Agents == {1, 2, 3}
Files  == {"f1", "f2"}
OpenStates == {"judging", "start_wait", "active", "wait_need"}
SettledStates == {"done", "converged", "lease_expired"}
MaxSeq == 3 + MaxResumes

VARIABLES
    status,             \* [Agents -> {"judging","start_wait","active","wait_need","done","converged","crashed","lease_expired"}]
    seq,                \* [Agents -> 1..MaxSeq] monotonic task sequence number
    nextSeq,            \* Next sequence number allocator
    planned,            \* [Agents -> BOOLEAN] whether TaskPlan has been registered
    planFiles,          \* [Agents -> SUBSET Files] declared path set
    touchedFiles,       \* [Agents -> SUBSET Files] concrete touched files (fail-open expansion)
    blockedBy,          \* [Agents -> SUBSET Agents] Stage-1 start_wait blockers
    convWith,           \* [Agents -> SUBSET Agents] open overlapping peers tracked for convergence
    coupledPairs,       \* SUBSET (Agents \X Agents) pairs <<a, x>> where x was open & coupled at a's delivery
    localCommits,       \* [Agents -> SUBSET (1..MaxSeq)] commits present in agent's local clone (contains)
    published,          \* SUBSET (1..MaxSeq) commits pushed to shared Git remote
    deliveredCommit,    \* [Agents -> 0..MaxSeq] commit ID delivered on TaskDone (0 if none)
    deliveredAncestry,  \* [Agents -> SUBSET (1..MaxSeq)] localCommits attested at delivery
    deliveredFiles,     \* [Agents -> SUBSET Files] fileset attested at delivery
    crashesUsed,        \* Count of CrashAgent transitions
    resumesUsed,        \* Count of TaskResume transitions
    staleWriteAccepted  \* TRUE only if fencing disabled and expired holder commits late

vars == <<status, seq, nextSeq, planned, planFiles, touchedFiles, blockedBy,
          convWith, coupledPairs, localCommits, published, deliveredCommit,
          deliveredAncestry, deliveredFiles, crashesUsed, resumesUsed, staleWriteAccepted>>

ConcreteFiles(a) == planFiles[a] \cup touchedFiles[a]

Overlaps(a, b) ==
    a # b /\ (ConcreteFiles(a) \cap ConcreteFiles(b) # {})

EarlierOpenPeers(a) ==
    { u \in Agents : u # a /\ seq[u] < seq[a] /\ status[u] \in OpenStates }

OverlappingEarlierOpen(a) ==
    { u \in EarlierOpenPeers(a) : Overlaps(a, u) }

PartnerOpenBlockers(a) ==
    IF EnforceSeqOrder
    THEN { u \in Agents : u # a /\ seq[u] < seq[a] /\ status[u] \in OpenStates /\ Overlaps(a, u) }
    ELSE { u \in Agents : u # a /\ status[u] \in OpenStates /\ Overlaps(a, u) }

MissingAncestry(a) ==
    { r \in Agents :
        r # a
        /\ status[r] \in {"done", "converged"}
        /\ deliveredCommit[r] # 0
        /\ (ConcreteFiles(a) \cap deliveredFiles[r] # {})
        /\ deliveredCommit[r] \notin localCommits[a] }

MissingConvergeAncestry(a) ==
    { x \in convWith[a] :
        status[x] \in {"done", "converged"}
        /\ deliveredCommit[x] # 0
        /\ deliveredCommit[x] \notin localCommits[a] }

TypeOK ==
    /\ status \in [Agents -> {"judging","start_wait","active","wait_need","done","converged","crashed","lease_expired"}]
    /\ seq \in [Agents -> 1..MaxSeq]
    /\ nextSeq \in 4..(MaxSeq + 1)
    /\ planned \in [Agents -> BOOLEAN]
    /\ planFiles \in [Agents -> SUBSET Files]
    /\ touchedFiles \in [Agents -> SUBSET Files]
    /\ blockedBy \in [Agents -> SUBSET Agents]
    /\ convWith \in [Agents -> SUBSET Agents]
    /\ coupledPairs \in SUBSET (Agents \X Agents)
    /\ localCommits \in [Agents -> SUBSET (1..MaxSeq)]
    /\ published \in SUBSET (1..MaxSeq)
    /\ deliveredCommit \in [Agents -> 0..MaxSeq]
    /\ deliveredAncestry \in [Agents -> SUBSET (1..MaxSeq)]
    /\ deliveredFiles \in [Agents -> SUBSET Files]
    /\ crashesUsed \in 0..MaxCrashes
    /\ resumesUsed \in 0..MaxResumes
    /\ staleWriteAccepted \in BOOLEAN

Init ==
    /\ status            = [a \in Agents |-> IF a = 1 THEN "active" ELSE "judging"]
    /\ seq               = [a \in Agents |-> a]
    /\ nextSeq           = 4
    /\ planned           = [a \in Agents |-> FALSE]
    /\ planFiles         = [a \in Agents |-> {}]
    /\ touchedFiles      = [a \in Agents |-> {}]
    /\ blockedBy         = [a \in Agents |-> {}]
    /\ convWith          = [a \in Agents |-> {}]
    /\ coupledPairs      = {}
    /\ localCommits      = [a \in Agents |-> {}]
    /\ published         = {}
    /\ deliveredCommit   = [a \in Agents |-> 0]
    /\ deliveredAncestry = [a \in Agents |-> {}]
    /\ deliveredFiles    = [a \in Agents |-> {}]
    /\ crashesUsed       = 0
    /\ resumesUsed       = 0
    /\ staleWriteAccepted = FALSE

\* 1. Stage-1 Admission (TaskStart Decision Engine -> active or start_wait)
AdmitActive(a) ==
    /\ status[a] = "judging"
    /\ status' = [status EXCEPT ![a] = "active"]
    /\ UNCHANGED <<seq, nextSeq, planned, planFiles, touchedFiles, blockedBy,
                   convWith, coupledPairs, localCommits, published, deliveredCommit,
                   deliveredAncestry, deliveredFiles, crashesUsed, resumesUsed, staleWriteAccepted>>

AdmitStartWait(a) ==
    /\ status[a] = "judging"
    /\ LET earlier == { u \in EarlierOpenPeers(a) : ~planned[u] } IN
       /\ earlier # {}
       /\ status'    = [status EXCEPT ![a] = "start_wait"]
       /\ blockedBy' = [blockedBy EXCEPT ![a] = earlier]
    /\ UNCHANGED <<seq, nextSeq, planned, planFiles, touchedFiles,
                   convWith, coupledPairs, localCommits, published, deliveredCommit,
                   deliveredAncestry, deliveredFiles, crashesUsed, resumesUsed, staleWriteAccepted>>

SettleStart(a) ==
    /\ status[a] = "start_wait"
    /\ \A u \in blockedBy[a] : planned[u] \/ status[u] \in SettledStates
    /\ status'    = [status EXCEPT ![a] = "active"]
    /\ blockedBy' = [blockedBy EXCEPT ![a] = {}]
    /\ UNCHANGED <<seq, nextSeq, planned, planFiles, touchedFiles,
                   convWith, coupledPairs, localCommits, published, deliveredCommit,
                   deliveredAncestry, deliveredFiles, crashesUsed, resumesUsed, staleWriteAccepted>>

\* 2. Stage-2 Planning (TaskPlan -> active or wait_need) and SettleNeed
TaskPlan(a, fset) ==
    /\ status[a] = "active"
    /\ ~planned[a]
    /\ fset \in {{"f1"}, {"f2"}}
    /\ LET overlapEarlier == { u \in EarlierOpenPeers(a) : (fset \cap ConcreteFiles(u)) # {} } IN
       /\ planned'   = [planned EXCEPT ![a] = TRUE]
       /\ planFiles' = [planFiles EXCEPT ![a] = fset]
       /\ status'    = [status EXCEPT ![a] = IF overlapEarlier # {} THEN "wait_need" ELSE "active"]
    /\ UNCHANGED <<seq, nextSeq, touchedFiles, blockedBy,
                   convWith, coupledPairs, localCommits, published, deliveredCommit,
                   deliveredAncestry, deliveredFiles, crashesUsed, resumesUsed, staleWriteAccepted>>

SettleNeed(a) ==
    /\ status[a] = "wait_need"
    /\ OverlappingEarlierOpen(a) = {}
    /\ status' = [status EXCEPT ![a] = "active"]
    /\ UNCHANGED <<seq, nextSeq, planned, planFiles, touchedFiles, blockedBy,
                   convWith, coupledPairs, localCommits, published, deliveredCommit,
                   deliveredAncestry, deliveredFiles, crashesUsed, resumesUsed, staleWriteAccepted>>

\* 3. Default fail-open scope expansion (touch undeclared file during active work)
FailOpenExpand(a, f) ==
    /\ status[a] = "active"
    /\ planned[a]
    /\ f \in Files \ ConcreteFiles(a)
    /\ touchedFiles' = [touchedFiles EXCEPT ![a] = @ \cup {f}]
    /\ UNCHANGED <<status, seq, nextSeq, planned, planFiles, blockedBy,
                   convWith, coupledPairs, localCommits, published, deliveredCommit,
                   deliveredAncestry, deliveredFiles, crashesUsed, resumesUsed, staleWriteAccepted>>

\* 4. Client local Git pull (updates contains ancestry from remote)
PullRemote(a) ==
    /\ status[a] \in {"active", "done"}
    /\ published \ localCommits[a] # {}
    /\ localCommits' = [localCommits EXCEPT ![a] = @ \cup published]
    /\ UNCHANGED <<status, seq, nextSeq, planned, planFiles, touchedFiles, blockedBy,
                   convWith, coupledPairs, published, deliveredCommit, deliveredAncestry,
                   deliveredFiles, crashesUsed, resumesUsed, staleWriteAccepted>>

\* 5. Delivery (TaskDone with PARTNER_OPEN + PULL_FIRST gates) and FinishConverge
TaskDone(a) ==
    /\ status[a] = "active"
    /\ planned[a]
    /\ PartnerOpenBlockers(a) = {}
    /\ (EnforcePullFirst => MissingAncestry(a) = {})
    /\ LET cid == seq[a]
           newLocal == localCommits[a] \cup {cid}
           followers == { x \in Agents :
                            x # a
                            /\ status[x] \in OpenStates
                            /\ (Overlaps(a, x) \/ a \in blockedBy[x]) }
       IN
       /\ status'            = [status EXCEPT ![a] = IF followers = {} THEN "converged" ELSE "done"]
       /\ convWith'          = [convWith EXCEPT ![a] = followers]
       /\ coupledPairs'      = coupledPairs \cup { <<a, x>> : x \in followers }
       /\ localCommits'      = [localCommits EXCEPT ![a] = newLocal]
       /\ published'         = published \cup {cid}
       /\ deliveredCommit'   = [deliveredCommit EXCEPT ![a] = cid]
       /\ deliveredAncestry' = [deliveredAncestry EXCEPT ![a] = newLocal]
       /\ deliveredFiles'    = [deliveredFiles EXCEPT ![a] = ConcreteFiles(a)]
    /\ UNCHANGED <<seq, nextSeq, planned, planFiles, touchedFiles, blockedBy,
                   crashesUsed, resumesUsed, staleWriteAccepted>>

FinishConverge(a) ==
    /\ status[a] = "done"
    /\ \A x \in convWith[a] : status[x] \in SettledStates
    /\ MissingConvergeAncestry(a) = {}
    /\ status'   = [status EXCEPT ![a] = "converged"]
    /\ convWith' = [convWith EXCEPT ![a] = {}]
    /\ UNCHANGED <<seq, nextSeq, planned, planFiles, touchedFiles, blockedBy,
                   coupledPairs, localCommits, published, deliveredCommit, deliveredAncestry,
                   deliveredFiles, crashesUsed, resumesUsed, staleWriteAccepted>>

\* 6. Crash, Lease Expiry, Generation Fencing, and TaskResume
CrashAgent(a) ==
    /\ crashesUsed < MaxCrashes
    /\ status[a] \in {"active", "start_wait", "wait_need"}
    /\ status'      = [status EXCEPT ![a] = "crashed"]
    /\ crashesUsed' = crashesUsed + 1
    /\ UNCHANGED <<seq, nextSeq, planned, planFiles, touchedFiles, blockedBy,
                   convWith, coupledPairs, localCommits, published, deliveredCommit,
                   deliveredAncestry, deliveredFiles, resumesUsed, staleWriteAccepted>>

ExpireLease(a) ==
    /\ EnableLeaseExpiry
    /\ status[a] = "crashed"
    /\ status'    = [status EXCEPT ![a] = "lease_expired"]
    \* Old task T-a settles as lease_expired; release any Stage-1 wait/converge edges pointing to T-a
    \* (in the server, TaskResume allocates a fresh task ID T-new, leaving T-a immutable & settled).
    /\ blockedBy' = [x \in Agents |-> IF x = a THEN {} ELSE blockedBy[x] \ {a}]
    /\ convWith'  = [x \in Agents |-> IF x = a THEN {} ELSE convWith[x] \ {a}]
    /\ UNCHANGED <<seq, nextSeq, planned, planFiles, touchedFiles, coupledPairs,
                   localCommits, published, deliveredCommit, deliveredAncestry,
                   deliveredFiles, crashesUsed, resumesUsed, staleWriteAccepted>>

StaleLateCommit(a) ==
    /\ status[a] = "lease_expired"
    /\ IF EnableFencing
       THEN UNCHANGED vars
       ELSE /\ staleWriteAccepted' = TRUE
            /\ UNCHANGED <<status, seq, nextSeq, planned, planFiles, touchedFiles,
                           blockedBy, convWith, coupledPairs, localCommits, published,
                           deliveredCommit, deliveredAncestry, deliveredFiles,
                           crashesUsed, resumesUsed>>

TaskResume(a) ==
    /\ resumesUsed < MaxResumes
    /\ status[a] = "lease_expired"
    /\ nextSeq <= MaxSeq
    /\ status'       = [status EXCEPT ![a] = "active"]
    /\ seq'          = [seq EXCEPT ![a] = nextSeq]
    /\ nextSeq'      = nextSeq + 1
    /\ localCommits' = [localCommits EXCEPT ![a] = @ \cup published]
    /\ resumesUsed'  = resumesUsed + 1
    /\ UNCHANGED <<planned, planFiles, touchedFiles, blockedBy,
                   convWith, coupledPairs, published, deliveredCommit, deliveredAncestry,
                   deliveredFiles, crashesUsed, staleWriteAccepted>>

AllSettled == \A a \in Agents : status[a] \in {"converged", "lease_expired"}

DoneStutter ==
    /\ AllSettled
    /\ UNCHANGED vars

Next ==
    \/ \E a \in Agents :
        \/ AdmitActive(a)
        \/ AdmitStartWait(a)
        \/ SettleStart(a)
        \/ \E fset \in {{"f1"}, {"f2"}} : TaskPlan(a, fset)
        \/ SettleNeed(a)
        \/ \E f \in Files : FailOpenExpand(a, f)
        \/ PullRemote(a)
        \/ TaskDone(a)
        \/ FinishConverge(a)
        \/ CrashAgent(a)
        \/ ExpireLease(a)
        \/ StaleLateCommit(a)
        \/ TaskResume(a)
    \/ DoneStutter

ProgressActions ==
    \E a \in Agents :
        \/ AdmitActive(a)
        \/ SettleStart(a)
        \/ \E fset \in {{"f1"}, {"f2"}} : TaskPlan(a, fset)
        \/ SettleNeed(a)
        \/ PullRemote(a)
        \/ TaskDone(a)
        \/ FinishConverge(a)
        \/ ExpireLease(a)

Spec == Init /\ [][Next]_vars /\ WF_vars(ProgressActions)

\* 1. Wait-for graph is strictly seq-ordered (u -> v implies seq[v] < seq[u] => DAG, no cycles)
SafetyAcyclicWaitFor ==
    \A a \in Agents :
        /\ (status[a] = "start_wait" => \A b \in blockedBy[a] : seq[b] < seq[a])
        /\ (status[a] = "wait_need"  => \A b \in OverlappingEarlierOpen(a) : seq[b] < seq[a])
        /\ (status[a] = "active" /\ planned[a] => \A b \in PartnerOpenBlockers(a) : seq[b] < seq[a])

\* 2. Delivery ancestry gate: no delivered commit misses a prior overlapping delivered commit
SafetyAncestryOnDelivery ==
    \A a, b \in Agents :
        (a # b
         /\ deliveredCommit[a] # 0
         /\ deliveredCommit[b] # 0
         /\ (deliveredFiles[a] \cap deliveredFiles[b] # {}))
        => (deliveredCommit[a] \in deliveredAncestry[b]
            \/ deliveredCommit[b] \in deliveredAncestry[a])

\* 3. Generation fencing: stale expired holder never has a late write accepted
SafetyFencing == ~staleWriteAccepted

\* 4. Crash-free coupled convergence: whenever b was open & coupled at a's delivery,
\*    once both converge (and overlap), both clones include each other's delivered commit.
\*    (Peers arriving or declaring overlap AFTER a already exited still preserve
\*    monotonic ancestry via SafetyAncestryOnDelivery.)
SafetyCrashFreeConvergence ==
    (crashesUsed = 0 /\ \A a \in Agents : status[a] = "converged") =>
        \A a, b \in Agents :
            (<<a, b>> \in coupledPairs /\ Overlaps(a, b)) =>
                (deliveredCommit[a] \in localCommits[b]
                 /\ deliveredCommit[b] \in localCommits[a])

\* 4b. Unconditional equal-HEAD convergence across coupled overlapping peers even after crash + resume
\*     (FALSIFIED directly on the N=3 core protocol in 13 states: an already-converged peer is not
\*      woken to pull a resumed peer's later commit, while SafetyAncestryOnDelivery still holds.)
SafetyCoreStrongConvergence ==
    (\A a \in Agents : status[a] \in {"converged", "lease_expired"}) =>
        \A a, b \in Agents :
            (a # b
             /\ status[a] = "converged"
             /\ status[b] = "converged"
             /\ (deliveredFiles[a] \cap deliveredFiles[b] # {})
             /\ (<<a, b>> \in coupledPairs \/ <<b, a>> \in coupledPairs))
            => (deliveredCommit[a] \in localCommits[b]
                /\ deliveredCommit[b] \in localCommits[a])

\* 5. Weak-fairness liveness
LivenessAllConverged == <>(\A a \in Agents : status[a] = "converged")
LivenessTermination  == <>(AllSettled)
=============================================================================
