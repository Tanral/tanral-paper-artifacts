#!/usr/bin/env bash
# One-command, 100% offline verification for the Tanral Research Artifact (Tier 1).
# Runs with zero network access, zero credentials, and zero third-party packages.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

echo "=== [1/5] Verifying SHA-256 checksums (CHECKSUMS.sha256) ==="
sha256sum -c CHECKSUMS.sha256

echo ""
echo "=== [2/5] Recomputing ALL Tables 4-7, E1/E2/E3, Sensitivities & 6 Egress Audits ==="
# Back up the archived JSON BEFORE running the script (the script writes back to the same path)
cp experiments/reproduced_tables_v1.9.json "$TMP_DIR/expected_reproduced_v1.9.json"
python3 experiments/reproduce_all_tables.py > "$TMP_DIR/reproduced_stdout.json"
diff -u "$TMP_DIR/expected_reproduced_v1.9.json" "$TMP_DIR/reproduced_stdout.json"
diff -u "$TMP_DIR/expected_reproduced_v1.9.json" experiments/reproduced_tables_v1.9.json
echo "PASS: Recomputed JSON matches archived experiments/reproduced_tables_v1.9.json byte-for-byte."

echo ""
echo "=== [3/5] Checking Table 8 Archived Microbenchmark Samples ==="
python3 - <<'PY'
import json
d = json.load(open("experiments/bench_control_plane_results.json", encoding="utf-8"))
b = d["benchmarks"]
for k in ("event_driven_wakeup_kernel_inproc", "event_driven_wakeup_http_e2e", "lease_post_expiry_release_server_ts", "task_plan_http", "mcp_tools_call_status_e2e", "mcp_cloud_spec_2hop_impact_e2e"):
    assert k in b, f"Missing benchmark key: {k}"
    v = b[k]
    print(f"  {k:36s} n={v['n']:3d}  p50={v['p50_ms']} ms  max={v['max_ms']} ms")
print("PASS: All 6 Table 8 microbenchmark sample arrays verified.")
PY

echo ""
echo "=== [4/5] Generating & Validating OpenAPI 3.1.0 Wire-Protocol Contract ==="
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
echo "=== [5/5] Verifying TLA+ Finite State Spaces & 6-State Counterexample (Python BFS) ==="
python3 tla/verify_tla_bfs.py

echo ""
echo "====================================================================="
echo "ALL TIER-1 OFFLINE VERIFICATION CHECKS PASSED!"
echo "====================================================================="
