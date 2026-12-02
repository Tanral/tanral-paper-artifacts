----------------------- MODULE TanralAcceptProtocol -----------------------
(*
  Abstract formal specification of Tanral's Conflict-Blocked Coordination
  and Bounded-Liveness Black-Box Cross-Verification Protocol.

  Models two overlapping tasks ("A" upstream leader, "B" downstream follower) across:
    - Forward wait window (W1): B waits on A and may author black-box tests for A
    - Converge wait window (W2): A waits on B to integrate and may author tests for B
    - Untrusted peer-authored tests: {passes, sound_catch, false_block, env_broken}
    - Mid-authoring peer crashes & bounded author-wait timeout
    - Active agent crashes, short-lease expiry, optional task resumption, and epoch fencing
    - Bounded-liveness safeguards: broken-test fault isolation, bounded retry cap (MaxBlocks),
      dispute/withdraw escape hatches, and final-HEAD evidence binding

  Designed for open formal verification (zero proprietary prompts, schemas, or deployment details).
*)

EXTENDS Naturals, FiniteSets

CONSTANTS
    MaxBlocks,          \* Maximum failing-acceptance blocks before forced release (e.g., 2 or 3)
    MaxResumes,         \* Bound on task resumptions per agent (keeps state space finite, e.g., 1)
    IsolateBroken,      \* TRUE: env_broken tests are isolated and never block implementer
    EnforceCap,         \* TRUE: after MaxBlocks failing rounds, next submission proceeds
    AllowDispute,       \* TRUE: checked agent may dispute a false-blocking test
    EnableLeaseExpiry,  \* TRUE: crashed active agent expires and releases waiting peer
    EnableFencing       \* TRUE: revived stale agent with old epoch cannot commit

ASSUME MaxBlocks \in Nat /\ MaxBlocks >= 1 /\ MaxResumes \in Nat

Agents == {"A", "B"}
Peer(a) == IF a = "A" THEN "B" ELSE "A"

VARIABLES
    state,              \* [Agents -> {"active","wait_w1","authoring","converge_w2","done","crashed","lease_expired"}]
    epoch,              \* [Agents -> Nat] monotonic fencing generation per agent
    activeEpoch,        \* Nat: currently authorized writer epoch on shared target scope
    head,               \* [Agents -> Nat] abstract commit id held by each agent (0 = base)
    publishedHead,      \* Nat: latest committed upstream version on shared branch
    nextCommit,         \* Nat: monotonic commit allocator
    checkState,         \* [Agents -> {"none","pending","active","broken","passed","disputed","withdrawn","cap_released","timed_out"}]
    checkQuality,       \* [Agents -> {"none","passes","sound_catch","false_block","env_broken"}]
    bugFixed,           \* [Agents -> BOOLEAN] whether real bug (sound_catch) has been fixed by rework
    blocks,             \* [Agents -> Nat] count of hard blocks experienced by target agent
    resumes,            \* [Agents -> Nat] count of task resumptions per agent
    boundCommit,        \* [Agents -> Nat] commit id bound to final acceptance verdict (0 = none)
    staleWriteAccepted  \* BOOLEAN: TRUE iff a revived stale-epoch agent illegally committed

vars == <<state, epoch, activeEpoch, head, publishedHead, nextCommit,
          checkState, checkQuality, bugFixed, blocks, resumes, boundCommit, staleWriteAccepted>>

-----------------------------------------------------------------------------
(* Type Invariant *)

States == {"active", "wait_w1", "authoring", "converge_w2", "done", "crashed", "lease_expired"}
CheckStates == {"none", "pending", "active", "broken", "passed", "disputed", "withdrawn", "cap_released", "timed_out"}
CheckQualities == {"none", "passes", "sound_catch", "false_block", "env_broken"}

TypeOK ==
    /\ state \in [Agents -> States]
    /\ epoch \in [Agents -> Nat]
    /\ activeEpoch \in Nat
    /\ head \in [Agents -> Nat]
    /\ publishedHead \in Nat
    /\ nextCommit \in Nat
    /\ checkState \in [Agents -> CheckStates]
    /\ checkQuality \in [Agents -> CheckQualities]
    /\ bugFixed \in [Agents -> BOOLEAN]
    /\ blocks \in [Agents -> Nat]
    /\ resumes \in [Agents -> Nat]
    /\ boundCommit \in [Agents -> Nat]
    /\ staleWriteAccepted \in BOOLEAN

-----------------------------------------------------------------------------
(* Initial State: A admitted as active leader; B admitted overlapping -> wait_w1 *)

Init ==
    /\ state = [a \in Agents |-> IF a = "A" THEN "active" ELSE "wait_w1"]
    /\ epoch = [a \in Agents |-> IF a = "A" THEN 1 ELSE 0]
    /\ activeEpoch = 1
    /\ head = [a \in Agents |-> 0]
    /\ publishedHead = 0
    /\ nextCommit = 1
    /\ checkState = [a \in Agents |-> "none"]
    /\ checkQuality = [a \in Agents |-> "none"]
    /\ bugFixed = [a \in Agents |-> FALSE]
    /\ blocks = [a \in Agents |-> 0]
    /\ resumes = [a \in Agents |-> 0]
    /\ boundCommit = [a \in Agents |-> 0]
    /\ staleWriteAccepted = FALSE

-----------------------------------------------------------------------------
(* Phase 1: Idle-Window Black-Box Test Authoring (W1 and W2) *)

StartAuthoring(author) ==
    LET target == Peer(author) IN
    /\ ( (author = "B" /\ state["B"] = "wait_w1" /\ state["A"] = "active")
       \/ (author = "A" /\ state["A"] = "converge_w2" /\ state["B"] = "active") )
    /\ checkState[target] = "none"
    /\ state' = [state EXCEPT ![author] = "authoring"]
    /\ checkState' = [checkState EXCEPT ![target] = "pending"]
    /\ UNCHANGED <<epoch, activeEpoch, head, publishedHead, nextCommit,
                   checkQuality, bugFixed, blocks, resumes, boundCommit, staleWriteAccepted>>

SubmitCheck(author, q) ==
    LET target == Peer(author)
        retState == IF author = "B" THEN "wait_w1" ELSE "converge_w2"
    IN
    /\ state[author] = "authoring"
    /\ checkState[target] = "pending"
    /\ q \in {"passes", "sound_catch", "false_block", "env_broken"}
    /\ state' = [state EXCEPT ![author] = retState]
    /\ checkQuality' = [checkQuality EXCEPT ![target] = q]
    /\ checkState' = [checkState EXCEPT ![target] =
                        IF q = "env_broken" /\ IsolateBroken THEN "broken" ELSE "active"]
    /\ UNCHANGED <<epoch, activeEpoch, head, publishedHead, nextCommit,
                   bugFixed, blocks, resumes, boundCommit, staleWriteAccepted>>

\* If a test writer crashes or stalls mid-authoring, the bounded author-wait timer releases the gate
AuthorWaitTimeout(target) ==
    /\ state[target] = "active"
    /\ checkState[target] = "pending"
    /\ checkState' = [checkState EXCEPT ![target] = "timed_out"]
    /\ UNCHANGED <<state, epoch, activeEpoch, head, publishedHead, nextCommit,
                   checkQuality, bugFixed, blocks, resumes, boundCommit, staleWriteAccepted>>

\* Author voluntarily withdraws an erroneous check
WithdrawCheck(author) ==
    LET target == Peer(author) IN
    /\ state[author] \in {"wait_w1", "converge_w2"}
    /\ checkState[target] = "active"
    /\ checkQuality[target] = "false_block"
    /\ checkState' = [checkState EXCEPT ![target] = "withdrawn"]
    /\ UNCHANGED <<state, epoch, activeEpoch, head, publishedHead, nextCommit,
                   checkQuality, bugFixed, blocks, resumes, boundCommit, staleWriteAccepted>>

-----------------------------------------------------------------------------
(* Phase 2: Gate Evaluation, Bounded Rework, Dispute, and Release *)

CheckFailsNow(target) ==
    /\ checkState[target] = "active"
    /\ ( (checkQuality[target] = "sound_catch" /\ ~bugFixed[target])
       \/ checkQuality[target] = "false_block"
       \/ (checkQuality[target] = "env_broken" /\ ~IsolateBroken) )

SubmitBlockedAndRework(a) ==
    /\ state[a] = "active"
    /\ epoch[a] = activeEpoch
    /\ CheckFailsNow(a)
    /\ (~EnforceCap \/ blocks[a] < MaxBlocks)
    /\ blocks' = [blocks EXCEPT ![a] = IF @ <= MaxBlocks THEN @ + 1 ELSE @]
    /\ bugFixed' = [bugFixed EXCEPT ![a] =
                      IF checkQuality[a] = "sound_catch" THEN TRUE ELSE @]
    /\ UNCHANGED <<state, epoch, activeEpoch, head, publishedHead, nextCommit,
                   checkState, checkQuality, resumes, boundCommit, staleWriteAccepted>>

DisputeCheck(a) ==
    /\ AllowDispute
    /\ state[a] = "active"
    /\ checkState[a] = "active"
    /\ checkQuality[a] = "false_block"
    /\ blocks[a] >= 1
    /\ checkState' = [checkState EXCEPT ![a] = "disputed"]
    /\ UNCHANGED <<state, epoch, activeEpoch, head, publishedHead, nextCommit,
                   checkQuality, bugFixed, blocks, resumes, boundCommit, staleWriteAccepted>>

\* Gate permits submission once any pending authoring finishes or times out, and check either passes or hits cap
GatePermitsFinish(a) ==
    /\ checkState[a] # "pending"
    /\ ( ~CheckFailsNow(a) \/ (EnforceCap /\ blocks[a] >= MaxBlocks) )

FinishUpstreamA ==
    /\ state["A"] = "active"
    /\ epoch["A"] = activeEpoch
    /\ GatePermitsFinish("A")
    /\ LET c == nextCommit
           newCS == IF checkState["A"] = "active"
                    THEN (IF CheckFailsNow("A") THEN "cap_released" ELSE "passed")
                    ELSE checkState["A"]
       IN
       /\ head' = [head EXCEPT !["A"] = c]
       /\ publishedHead' = c
       /\ nextCommit' = c + 1
       /\ checkState' = [checkState EXCEPT !["A"] = newCS]
       /\ boundCommit' = [boundCommit EXCEPT !["A"] = IF newCS \in {"none", "timed_out"} THEN 0 ELSE c]
       /\ IF state["B"] \in {"wait_w1", "authoring"}
          THEN /\ state' = [state EXCEPT !["A"] = "converge_w2", !["B"] = "active"]
               /\ epoch' = [epoch EXCEPT !["B"] = activeEpoch + 1]
               /\ activeEpoch' = activeEpoch + 1
          ELSE /\ state' = [state EXCEPT !["A"] = "done"]
               /\ UNCHANGED <<epoch, activeEpoch>>
    /\ UNCHANGED <<checkQuality, bugFixed, blocks, resumes, staleWriteAccepted>>

FinishDownstreamB ==
    /\ state["B"] = "active"
    /\ epoch["B"] = activeEpoch
    /\ GatePermitsFinish("B")
    /\ LET c == nextCommit
           newCS == IF checkState["B"] = "active"
                    THEN (IF CheckFailsNow("B") THEN "cap_released" ELSE "passed")
                    ELSE checkState["B"]
       IN
       /\ head' = [head EXCEPT !["B"] = c]
       /\ publishedHead' = c
       /\ nextCommit' = c + 1
       /\ checkState' = [checkState EXCEPT !["B"] = newCS]
       /\ boundCommit' = [boundCommit EXCEPT !["B"] = IF newCS \in {"none", "timed_out"} THEN 0 ELSE c]
       /\ state' = [state EXCEPT !["B"] = "done"]
    /\ UNCHANGED <<epoch, activeEpoch, checkQuality, bugFixed, blocks, resumes, staleWriteAccepted>>

ConvergeUpstreamA ==
    /\ state["A"] \in {"converge_w2", "authoring"}
    /\ state["B"] \in {"done", "lease_expired"}
    /\ state' = [state EXCEPT !["A"] = "done"]
    /\ head' = [head EXCEPT !["A"] = publishedHead]
    /\ boundCommit' = [boundCommit EXCEPT !["A"] =
                         IF (checkState["A"] \notin {"none", "timed_out"}
                             \/ checkState["B"] \notin {"none", "timed_out"})
                         THEN publishedHead ELSE 0]
    /\ UNCHANGED <<epoch, activeEpoch, publishedHead, nextCommit,
                   checkState, checkQuality, bugFixed, blocks, resumes, staleWriteAccepted>>

-----------------------------------------------------------------------------
(* Phase 3: Crashes (Active or Mid-Authoring), Short-Lease Expiry, Resume, and Fencing *)

CrashAgent(a) ==
    /\ state[a] \in {"active", "authoring"}
    /\ state' = [state EXCEPT ![a] = "crashed"]
    /\ UNCHANGED <<epoch, activeEpoch, head, publishedHead, nextCommit,
                   checkState, checkQuality, bugFixed, blocks, resumes, boundCommit, staleWriteAccepted>>

ExpireLease(a) ==
    /\ EnableLeaseExpiry
    /\ state[a] = "crashed"
    /\ IF a = "A" /\ state["B"] \in {"wait_w1", "authoring"}
       THEN /\ state' = [state EXCEPT !["A"] = "lease_expired", !["B"] = "active"]
            /\ epoch' = [epoch EXCEPT !["B"] = activeEpoch + 1]
            /\ activeEpoch' = activeEpoch + 1
       ELSE /\ state' = [state EXCEPT ![a] = "lease_expired"]
            /\ UNCHANGED <<epoch, activeEpoch>>
    /\ UNCHANGED <<head, publishedHead, nextCommit, checkState, checkQuality,
                   bugFixed, blocks, resumes, boundCommit, staleWriteAccepted>>

\* Replacement worker resumes an expired task cleanly once no peer holds active lock
ResumeExpired(a) ==
    /\ state[a] = "lease_expired"
    /\ resumes[a] < MaxResumes
    /\ state[Peer(a)] \in {"done", "lease_expired"}
    /\ state' = [state EXCEPT ![a] = "active"]
    /\ epoch' = [epoch EXCEPT ![a] = activeEpoch + 1]
    /\ activeEpoch' = activeEpoch + 1
    /\ head' = [head EXCEPT ![a] = publishedHead]
    /\ resumes' = [resumes EXCEPT ![a] = @ + 1]
    /\ UNCHANGED <<publishedHead, nextCommit, checkState, checkQuality,
                   bugFixed, blocks, boundCommit, staleWriteAccepted>>

\* Revived stale leader attempts a late commit with outdated epoch
StaleLeaderLateCommit ==
    /\ state["A"] = "lease_expired"
    /\ state["B"] \in {"active", "done"}
    /\ epoch["A"] < activeEpoch
    /\ ~staleWriteAccepted
    /\ IF EnableFencing
       THEN UNCHANGED vars
       ELSE /\ staleWriteAccepted' = TRUE
            /\ UNCHANGED <<state, epoch, activeEpoch, head, publishedHead, nextCommit,
                           checkState, checkQuality, bugFixed, blocks, resumes, boundCommit>>

-----------------------------------------------------------------------------
(* Next-State Relation and Fairness *)

Next ==
    \/ \E a \in Agents: StartAuthoring(a)
    \/ \E a \in Agents, q \in {"passes", "sound_catch", "false_block", "env_broken"}: SubmitCheck(a, q)
    \/ \E a \in Agents: AuthorWaitTimeout(a)
    \/ \E a \in Agents: WithdrawCheck(a)
    \/ \E a \in Agents: SubmitBlockedAndRework(a)
    \/ \E a \in Agents: DisputeCheck(a)
    \/ FinishUpstreamA
    \/ FinishDownstreamB
    \/ ConvergeUpstreamA
    \/ \E a \in Agents: CrashAgent(a)
    \/ \E a \in Agents: ExpireLease(a)
    \/ \E a \in Agents: ResumeExpired(a)
    \/ StaleLeaderLateCommit
    \/ (\A a \in Agents: state[a] \in {"done", "lease_expired"}) /\ UNCHANGED vars

\* Weak fairness on deterministic protocol progress (NOT forcing optional DisputeCheck or WithdrawCheck!)
ProgressActions ==
    \/ \E a \in Agents, q \in {"passes", "sound_catch", "false_block", "env_broken"}: SubmitCheck(a, q)
    \/ \E a \in Agents: AuthorWaitTimeout(a)
    \/ \E a \in Agents: SubmitBlockedAndRework(a)
    \/ FinishUpstreamA
    \/ FinishDownstreamB
    \/ ConvergeUpstreamA
    \/ \E a \in Agents: ExpireLease(a)

Spec == Init /\ [][Next]_vars /\ WF_vars(ProgressActions)

-----------------------------------------------------------------------------
(* Formal Safety & Bounded-Liveness Properties *)

\* I1 (Conflict Safety): Overlapping tasks A and B are never simultaneously active writers
SafetyNoConcurrentWrite ==
    ~(state["A"] = "active" /\ state["B"] = "active")

\* I1b (Fencing Safety): A revived stale-epoch leader can never commit after lease expiry
SafetyStaleWriteRejected ==
    ~staleWriteAccepted

\* I2a (Normal Commit Convergence): When both agents finish without post-exit crash resume,
\* they converge to the exact same final HEAD
SafetyNormalConvergence ==
    (state["A"] = "done" /\ state["B"] = "done" /\ resumes["A"] = 0 /\ resumes["B"] = 0) =>
        (head["A"] = head["B"] /\ head["A"] = publishedHead /\ publishedHead > 0)

\* I2-strong (Unconditional Strong Equal-HEAD — intentionally falsified by 6-step crash-resume counterexample;
\* checked via StrongConvergenceCounterexample.cfg)
SafetyStrongConvergence ==
    (state["A"] = "done" /\ state["B"] = "done") =>
        (head["A"] = head["B"])

\* I2b (Monotonic Ancestry / Zero Lost Updates): Even under crash + post-exit task_resume,
\* the final published HEAD strictly inherits all completed commits
SafetyMonotonicAncestry ==
    (state["A"] = "done" /\ state["B"] = "done") =>
        (head["A"] > 0 /\ head["B"] > 0 /\ (head["A"] = publishedHead \/ head["B"] = publishedHead))

\* I2b (Evidence Binding): Any non-empty acceptance verdict on a completed task binds to its final HEAD
SafetyEvidenceBinding ==
    \A a \in Agents:
        (state[a] = "done" /\ boundCommit[a] # 0) => (boundCommit[a] = head[a])

\* I3a (Bounded Blocking): No agent is ever blocked more than MaxBlocks times
SafetyBoundedBlocks ==
    EnforceCap => (\A a \in Agents: blocks[a] <= MaxBlocks)

\* I3b (Fault Isolation): Environment-broken tests never waste a rework block on the implementer
SafetyBrokenNeverBlocks ==
    \A a \in Agents: (checkQuality[a] = "env_broken") => (blocks[a] = 0)

\* I3-Liveness (Temporal Eventual Termination): Every execution eventually terminates cleanly
\* without deadlock even if agents never invoke optional dispute/withdraw!
LivenessTermination ==
    <>(\A a \in Agents: state[a] \in {"done", "lease_expired"})

=============================================================================
