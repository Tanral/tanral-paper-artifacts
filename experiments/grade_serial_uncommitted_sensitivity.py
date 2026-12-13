#!/usr/bin/env python3
"""Offline uncommitted-leader merge audit for CooperBench serial arms (v2.4).

Evaluates every uncommitted-leader pair in Phase 2 `arm2_serial_matched` (Serial-Req)
and Phase 2.1 `arm2_serial_with_summary` (Serial+Summary) inside network-isolated
(`--network none`) CooperBench Docker containers at the exact frozen `base_commit`:

  1. Failure-rescue sensitivity: tests whether 3-way merging uncommitted leader
     (`agent{f1}.patch`) and follower (`agent{f2}.patch`) working-tree diffs rescues
     any originally failed pair. If a clean merge occurs, the script explicitly flags
     `feature_grading_status = "requires_feature_grading"` (with `merged_both_pass = None`)
     instead of assuming pass or fail without executing both feature test suites.
  2. Descriptive overlap audit (not a pass-rate rule): also checks whether the never-delivered
     leader diff and follower's final diff conflict on the 6 originally-passing uncommitted
     `Serial+Summary` pairs, documenting why two independent implementations of the same
     feature collide (and recording image digests and whether an exact or same-repo cached
     image was used for the merge-only check).

Usage:
  # Print summary from archived JSON without running Docker:
  python3 experiments/grade_serial_uncommitted_sensitivity.py --summary-only

  # Re-run Docker 3-way merge audit (read-only by default; pass --write to update JSON):
  python3 experiments/grade_serial_uncommitted_sensitivity.py [--write]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

EXP = Path(__file__).resolve().parent
RUNS = EXP / "runs"
MANIFEST = EXP / "manifests" / "manifest_c1_30.json"
OUT_JSON = EXP / "serial_uncommitted_sensitivity.json"

REPO_IMAGE_PREFIX = {
    "dottxt_ai_outlines_task": "akhatua/cooperbench-dottxt-ai-outlines",
    "dspy_task": "akhatua/cooperbench-dspy",
    "go_chi_task": "akhatua/cooperbench-go-chi",
    "huggingface_datasets_task": "akhatua/cooperbench-huggingface-datasets",
    "llama_index_task": "akhatua/cooperbench-llama-index",
    "openai_tiktoken_task": "akhatua/cooperbench-openai-tiktoken",
    "pallets_click_task": "akhatua/cooperbench-pallets-click",
    "pallets_jinja_task": "akhatua/cooperbench-pallets-jinja",
    "pillow_task": "akhatua/cooperbench-pillow",
    "react_hook_form_task": "akhatua/cooperbench-react-hook-form",
    "samuelcolvin_dirty_equals_task": "akhatua/cooperbench-samuelcolvin-dirty-equals",
    "typst_task": "akhatua/cooperbench-typst",
}


def local_images() -> set[str]:
    out = subprocess.check_output(
        ["docker", "images", "--format", "{{.Repository}}:{{.Tag}}"], text=True
    )
    return {line.strip() for line in out.splitlines() if line.strip()}


def image_digest(image: str) -> str:
    try:
        out = subprocess.check_output(
            ["docker", "image", "inspect", "--format", "{{if .RepoDigests}}{{index .RepoDigests 0}}{{else}}{{.Id}}{{end}}", image],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        return out
    except Exception:
        return ""


def resolve_image(repo: str, task_id: int, cached: set[str]) -> tuple[str | None, bool]:
    """Return (image_name, is_exact_task_image). Falls back to another cached task of the same repo."""
    prefix = REPO_IMAGE_PREFIX.get(repo, "")
    if not prefix:
        return None, False
    exact = f"{prefix}:task{task_id}"
    if exact in cached:
        return exact, True
    same_repo = sorted(
        img for img in cached
        if img.startswith(f"{prefix}:task") and not img.endswith("-oh") and "-node" not in img
    )
    if same_repo:
        return same_repo[0], False
    return None, False


def parse_base_sha(it: dict[str, Any]) -> str:
    fstr = "_".join(f"f{f}" for f in sorted(int(x) for x in it["features"]))
    for arm in ("arm1_baseline", "arm3_local_default", "arm_bare_mutex", "arm2_serial_matched"):
        p = RUNS / "phase2_c1_deepseek30" / arm / "seed1" / it["repo"] / str(int(it["task_id"])) / fstr / "eval.json"
        if p.exists():
            m = re.search(r"HEAD is now at ([0-9a-f]{7,})", p.read_text(errors="ignore"))
            if m:
                return m.group(1)
    return ""


def three_way_merge_in_docker(
    image: str, base_sha: str, p1_path: Path, p2_path: Path
) -> tuple[str, int, str]:
    """Attempt a clean 3-way Git merge of p1 and p2 atop exact `base_sha` inside `--network none` Docker."""
    with tempfile.TemporaryDirectory(prefix="tanral_serial_sens_") as td:
        td_p = Path(td)
        (td_p / "p1.patch").write_bytes(p1_path.read_bytes())
        (td_p / "p2.patch").write_bytes(p2_path.read_bytes())
        script = f"""set -u
cd /workspace/repo 2>/dev/null || cd /repo
git config user.email "audit@tanral.local"
git config user.name "audit"
git reset --hard {base_sha} >/dev/null 2>&1 || exit 19
git clean -fd >/dev/null 2>&1 || true
git checkout -b b1 {base_sha} >/dev/null 2>&1 || exit 19
git apply --whitespace=nowarn /mnt/p1.patch >/dev/null 2>&1 || exit 20
git add -A && git commit --no-verify -m "p1" >/dev/null 2>&1 || exit 20
git checkout -b b2 {base_sha} >/dev/null 2>&1 || exit 19
git apply --whitespace=nowarn /mnt/p2.patch >/dev/null 2>&1 || exit 20
git add -A && git commit --no-verify -m "p2" >/dev/null 2>&1 || exit 20
git merge --no-verify --no-edit b1 >/tmp/merge.out 2>&1
rc=$?
if [ $rc -ne 0 ]; then
  git status --short
  exit 21
fi
git diff {base_sha} HEAD > /mnt/merged.patch
exit 0
"""
        proc = subprocess.run(
            [
                "docker", "run", "--rm", "--network", "none",
                "--entrypoint", "bash",
                "-v", f"{td}:/mnt",
                image, "-c", script,
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if proc.returncode == 0:
            return "clean", 0, ""
        if proc.returncode == 21:
            return "conflict_rc_21", 21, (proc.stdout + "\n" + proc.stderr).strip()[:400]
        if proc.returncode == 20:
            return "patch_apply_failed_rc_20", 20, (proc.stdout + "\n" + proc.stderr).strip()[:400]
        if proc.returncode == 19:
            return "base_commit_unavailable_rc_19", 19, (proc.stdout + "\n" + proc.stderr).strip()[:400]
        return f"infra_error_rc_{proc.returncode}", proc.returncode, (proc.stdout + "\n" + proc.stderr).strip()[:400]


def print_summary(results: dict[str, list[dict[str, Any]]]) -> None:
    for arm, rows in results.items():
        failed = [r for r in rows if not r.get("orig_pass")]
        passed = [r for r in rows if r.get("orig_pass")]
        clean_failed = sum(1 for r in failed if r.get("merge_status") == "clean")
        needs_grade = sum(
            1 for r in rows if r.get("feature_grading_status") == "requires_feature_grading"
        )
        passed_conflicts = sum(
            1 for r in passed
            if (r.get("descriptive_remerge_status") or r.get("uniform_strict_merge_status") or r.get("merge_status")) == "conflict_rc_21"
        )
        print(
            f"{arm}: uncommitted={len(rows)} (orig_fail={len(failed)}, orig_pass={len(passed)}) | "
            f"clean_merges_in_failed={clean_failed} | requires_feature_grading={needs_grade} | "
            f"descriptive_remerge_conflicts_in_orig_pass={passed_conflicts}/{len(passed)}"
        )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Offline uncommitted-leader merge audit for CooperBench serial arms.")
    ap.add_argument(
        "--summary-only",
        action="store_true",
        help="Summarize archived serial_uncommitted_sensitivity.json without running Docker.",
    )
    ap.add_argument(
        "--write",
        action="store_true",
        help="Write fresh audit results to experiments/serial_uncommitted_sensitivity.json (default is read-only).",
    )
    args = ap.parse_args(argv)

    if args.summary_only:
        if not OUT_JSON.exists():
            print(f"Error: {OUT_JSON} not found.")
            return 2
        print_summary(json.loads(OUT_JSON.read_text(encoding="utf-8")))
        return 0

    items = json.loads(MANIFEST.read_text(encoding="utf-8"))
    cached = local_images()
    digest_cache: dict[str, str] = {}
    arm_specs = [
        ("arm2_serial_matched", RUNS / "phase2_c1_deepseek30" / "arm2_serial_matched"),
        ("arm2_serial_with_summary", RUNS / "phase2_v21_factorial" / "arm2_serial_with_summary"),
    ]
    results: dict[str, list[dict[str, Any]]] = {}

    for arm, arm_root in arm_specs:
        rows: list[dict[str, Any]] = []
        for it in items:
            f1, f2 = sorted(int(x) for x in it["features"])
            fstr = f"f{f1}_f{f2}"
            d = arm_root / "seed1" / it["repo"] / str(int(it["task_id"])) / fstr
            res = json.loads((d / "result.json").read_text(encoding="utf-8"))
            ev = json.loads((d / "eval.json").read_text(encoding="utf-8"))
            base_sha = parse_base_sha(it)
            h1 = str((res.get("agents") or {}).get("agent1", {}).get("head_commit") or "")
            if not (base_sha and h1.startswith(base_sha)):
                continue

            p1 = d / f"agent{f1}.patch"
            p2 = d / f"agent{f2}.patch"
            p1_b = p1.stat().st_size if p1.exists() else 0
            p2_b = p2.stat().st_size if p2.exists() else 0
            orig_pass = bool(ev.get("both_passed"))
            img, exact_img = resolve_image(it["repo"], int(it["task_id"]), cached)

            row: dict[str, Any] = {
                "id": it["id"],
                "orig_pass": orig_pass,
                "p1_bytes": p1_b,
                "p2_bytes": p2_b,
            }
            if img is None:
                row["note"] = "image_not_local"
                if p1_b == 0 or p2_b == 0:
                    row["empty_patch_detected"] = True
                rows.append(row)
                continue

            if p1_b == 0 or p2_b == 0:
                row["merge_status"] = "one_patch_empty"
                row["feature_grading_status"] = "skipped_empty_patch"
                row["f1"] = False
                row["f2"] = False
                row["merged_both_pass"] = False
                rows.append(row)
                continue

            m_status, rc, detail = three_way_merge_in_docker(img, base_sha, p1, p2)
            if img not in digest_cache:
                digest_cache[img] = image_digest(img)
            row["merge_status"] = m_status
            row["merge_image"] = img
            row["merge_image_digest"] = digest_cache[img]
            row["exact_task_image"] = exact_img

            if orig_pass:
                row["note"] = "already_passed_follower_only_descriptive_remerge_audit"
                row["descriptive_remerge_status"] = m_status
                if m_status == "clean":
                    row["feature_grading_status"] = "requires_feature_grading"
                else:
                    row["feature_grading_status"] = "skipped_merge_failed"
            else:
                if m_status == "clean":
                    # Never assume pass or fail without executing both feature test suites.
                    row["feature_grading_status"] = "requires_feature_grading"
                    row["f1"] = None
                    row["f2"] = None
                    row["merged_both_pass"] = None
                else:
                    row["feature_grading_status"] = "skipped_merge_failed"
                    row["f1"] = False
                    row["f2"] = False
                    row["merged_both_pass"] = False
            if detail:
                row["merge_detail"] = detail
            rows.append(row)
        results[arm] = rows

    if args.write:
        OUT_JSON.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print_summary(results)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
