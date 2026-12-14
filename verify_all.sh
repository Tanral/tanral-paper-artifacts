#!/usr/bin/env bash
# One-command, 100% offline verification for the Tanral Research Artifact (Release v1.1.11).
# Runs with zero network access, zero credentials, and zero third-party packages.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

echo "=== [1/9] Verifying SHA-256 checksums (CHECKSUMS.sha256) ==="
sha256sum -c CHECKSUMS.sha256

echo ""
echo "=== [2/9] Recomputing 427 Online/Ablation Runs & 6 Egress Audits ==="
cp experiments/reproduced_tables_v1.9.json "$TMP_DIR/expected_reproduced_v1.9.json"
python3 experiments/reproduce_all_tables.py > "$TMP_DIR/reproduced_stdout.json"
diff -u "$TMP_DIR/expected_reproduced_v1.9.json" "$TMP_DIR/reproduced_stdout.json"
diff -u "$TMP_DIR/expected_reproduced_v1.9.json" experiments/reproduced_tables_v1.9.json
echo "PASS: Recomputed 427-run JSON matches archived experiments/reproduced_tables_v1.9.json byte-for-byte."

echo ""
echo "=== [3/9] Recomputing 383 Controlled & Follow-Up Runs (Stages 1-5) ==="
cp experiments/phase2_results_summary.json "$TMP_DIR/expected_phase2.json"
python3 experiments/analyze_phase2.py > "$TMP_DIR/phase2_stdout.txt"
python3 - "$TMP_DIR/expected_phase2.json" experiments/phase2_results_summary.json <<'PY'
import json, sys
a = json.load(open(sys.argv[1], encoding="utf-8"))
b = json.load(open(sys.argv[2], encoding="utf-8"))
a.pop("generated_at", None)
b.pop("generated_at", None)
assert a == b, "Mismatch between recomputed and archived phase2_results_summary.json!"
assert b["total_runs"] == 383, f"Expected 383 controlled/follow-up runs, got {b['total_runs']}"
print(f"PASS: All {b['total_runs']} controlled/follow-up runs match archived phase2_results_summary.json identically (total corpus = 427 + 383 = 810 runs).")
PY
cp "$TMP_DIR/expected_phase2.json" experiments/phase2_results_summary.json

echo ""
echo "=== [4/9] Checking Offline Serial Sensitivity & N=3 Solo Replay Summaries ==="
python3 experiments/grade_serial_uncommitted_sensitivity.py --summary-only
python3 experiments/grade_n3_individual_patches.py --summary-only

echo ""
echo "=== [5/9] Checking Archived Microbenchmark, Resilience & OS SIGSTOP Fencing JSONs ==="
# Note: validates archived JSON outputs without requiring the closed-source offline server binary.
python3 - <<'PY'
import json
d = json.load(open("experiments/bench_control_plane_results.json", encoding="utf-8"))
b = d["benchmarks"]
total_n = 0
for k in ("event_driven_wakeup_kernel_inproc", "event_driven_wakeup_http_e2e", "lease_post_expiry_release_server_ts", "task_plan_http_typical_small", "task_plan_http", "mcp_tools_call_status_e2e", "mcp_cloud_spec_2hop_impact_e2e"):
    assert k in b, f"Missing benchmark key: {k}"
    v = b[k]
    total_n += v["n"]
    print(f"  {k:36s} n={v['n']:3d}  p50={v['p50_ms']} ms  max={v['max_ms']} ms")
assert total_n == 500, f"Expected 500 loopback microbenchmark samples, got {total_n}"
r = json.load(open("experiments/bench_resilience_n3_results.json", encoding="utf-8"))
assert r["server_sigkill_wal_recovery"]["trials_passed"] == 10
assert r["n3_healthy_chain"]["trials_passed"] == 10
assert r["n3_middle_agent_crash"]["trials_passed"] == 10
sf = json.load(open("experiments/bench_sigstop_fencing_results.json", encoding="utf-8"))["sigstop_sigcont_fencing"]
assert sf["trials_passed"] == 10 and sf["stale_heartbeat_fenced_409"] == 10 and sf["stale_done_fenced_409"] == 10 and sf["zero_stale_state_mutations"] == 10
print(f"PASS: All 7 microbenchmark arrays, 35 local resilience/security checks, and 10/10 OS SIGSTOP/SIGCONT fencing trials (wakeup p50={sf['post_expiry_wakeup_ms']['p50_ms']} ms) verified.")
PY

echo ""
echo "=== [6/9] Generating & Validating OpenAPI 3.1.0 Wire-Protocol Contract ==="
node contracts/openapi.mjs > "$TMP_DIR/tanral_openapi.json"
python3 - "$TMP_DIR/tanral_openapi.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
assert d["openapi"] == "3.1.0"
assert d["info"]["version"] == "2.5.2-neon"
assert len(d["paths"]) == 21
print(f"PASS: OpenAPI {d['openapi']} | {d['info']['title']} | version={d['info']['version']} | {len(d['paths'])} paths")
PY

echo ""
echo "=== [7/9] Verifying N=3 Core Protocol TLA+ Spec (7 Configs, Python BFS) ==="
python3 tla/verify_core_bfs.py

echo ""
echo "=== [8/9] Verifying Companion 2-Agent Accept TLA+ Spec & 6-State Counterexample (Python BFS) ==="
python3 tla/verify_tla_bfs.py

echo ""
echo "=== [9/9] Auditing State-Level Invariants Across All 269 Archived Server Snapshots ==="
python3 tla/audit_server_logs.py

echo ""
echo "========================================================================="
echo "ALL 9 RELEASE v1.1.11 OFFLINE VERIFICATION CHECKS PASSED (810 RUNS)!"
echo "========================================================================="
