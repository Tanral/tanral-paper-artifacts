#!/usr/bin/env python3
"""Offline solo-agent patch grader for Stage 4b N=3 CooperBench pilot (v2.5).

Usage examples:
  # Summarize archived solo-patch records without requiring Docker or dataset files:
  python3 experiments/grade_n3_individual_patches.py --summary-only

  # Replay one feature using CooperBench's runner.sh inside --network none Docker
  # (default mode is read-only; pass --out PATH to archive replay output JSON, or
  # --write to update eval.json only when all features yield clean test verdicts):
  python3 experiments/grade_n3_individual_patches.py \
      --dataset-dir "$COOPERBENCH_DATASET_DIR" \
      --arm coop_n3 --task pallets_jinja_task:1621 --feature 3

  python3 experiments/grade_n3_individual_patches.py \
      --dataset-dir "$COOPERBENCH_DATASET_DIR" \
      --arm coop_n3 --task pallets_click_task:2068 --feature 1

Notes on offline replayability:
  - Matches frozen CooperBench `test_solo` by filtering test-file diff sections
    (`/test_`, `/tests/`, `_test.py`, `/test/`, `tests.py`) out of each candidate
    agent patch before applying the official feature `tests.patch`.
  - Mounts a temporary patch directory at /patches inside `--network none` Docker
    and invokes CooperBench's `runner.sh` with the official relative-filename
    interface (`tests.patch` `agent.patch`), skipping `pip install/uninstall` lines
    so preinstalled container packages are used strictly offline (reproducing
    Jinja 1/3 [F3: 49/49], Click 2/3 [F1: 68/68, F4: 68/68], and Datasets 1/3).
  - Pass `--run-pip-online` to execute unmodified `runner.sh` including `pip`
    steps with container networking enabled.
  - `tiktoken` tests require external `cl100k_base` encoding assets unavailable
    under `--network none`; such cases are classified as `missing_resource`
    (`passed=None`), separated from decided pass/fail denominators and `grader_error`.
  - Exit codes: 0 if all evaluated features reached clean test verdicts; 3 if no
    grader errors occurred but at least one feature hit `missing_resource`; 1 on
    any `grader_error`; 2 on invalid CLI arguments.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

EXP = Path(__file__).resolve().parent
N3_ROOT = EXP / "runs" / "phase2_n3_pilot"

REPO_IMAGE_PREFIX = {
    "dottxt_ai_outlines_task": "akhatua/cooperbench-dottxt-ai-outlines",
    "huggingface_datasets_task": "akhatua/cooperbench-huggingface-datasets",
    "openai_tiktoken_task": "akhatua/cooperbench-openai-tiktoken",
    "pallets_click_task": "akhatua/cooperbench-pallets-click",
    "pallets_jinja_task": "akhatua/cooperbench-pallets-jinja",
}

MISSING_RESOURCE_PATTERNS = (
    "Temporary failure in name resolution",
    "Failed to establish a new connection",
    "NewConnectionError",
    "NameResolutionError",
    "openaipublic.blob.core.windows.net",
    "Could not find a version that satisfies",
    "No matching distribution found",
    "OfflineModeIsEnabled",
    "Failed to resolve",
)


def local_images() -> set[str]:
    out = subprocess.check_output(
        ["docker", "images", "--format", "{{.Repository}}:{{.Tag}}"], text=True
    )
    return {line.strip() for line in out.splitlines() if line.strip()}


def image_digest(image: str) -> str:
    try:
        return subprocess.check_output(
            [
                "docker", "image", "inspect", "--format",
                "{{if .RepoDigests}}{{index .RepoDigests 0}}{{else}}{{.Id}}{{end}}",
                image,
            ],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:
        return ""


def sanitize_and_filter_test_files(patch_content: str) -> str:
    """Match frozen CooperBench `sandbox._sanitize_patch` + `_filter_test_files`."""
    if not patch_content:
        return ""
    content = patch_content.replace("'\\''", "'")
    filtered_lines: list[str] = []
    skip_until_next_diff = False
    for line in content.split("\n"):
        if line.startswith("diff --git"):
            skip_until_next_diff = (
                "/test_" in line
                or "/tests/" in line
                or "_test.py" in line
                or "/test/" in line
                or "tests.py" in line
            )
        if not skip_until_next_diff:
            filtered_lines.append(line)
    result = "\n".join(filtered_lines)
    if result.strip() and not result.endswith("\n"):
        result += "\n"
    return result if result.strip() else ""


def parse_pytest_counts(output: str) -> tuple[int, int, bool]:
    """Return (tests_passed, tests_failed, saw_pytest_summary)."""
    passed = failed = 0
    saw_summary = False
    for line in reversed(output.splitlines()):
        if re.search(r"=+\s+.*\b(passed|failed|error|errors)\b.*=+", line):
            m_p = re.search(r"(\d+)\s+passed\b", line)
            m_f = re.search(r"(\d+)\s+failed\b", line)
            m_e = re.search(r"(\d+)\s+errors?\b", line)
            if m_p or m_f or m_e:
                passed = int(m_p.group(1)) if m_p else 0
                failed = (int(m_f.group(1)) if m_f else 0) + (int(m_e.group(1)) if m_e else 0)
                saw_summary = True
                break
    return passed, failed, saw_summary


def strip_pip_commands(runner_text: str) -> str:
    """Create an offline runner variant that skips pip install/uninstall lines."""
    out_lines: list[str] = []
    for line in runner_text.splitlines():
        if re.match(r"^\s*pip\s+(install|uninstall)\b", line):
            out_lines.append(f"# [offline preinstalled-deps mode skipped] {line}")
        else:
            out_lines.append(line)
    return "\n".join(out_lines) + "\n"


def grade_single_feature_in_docker(
    dataset_dir: Path,
    image: str,
    repo: str,
    task_id: int,
    fid: int,
    patch_path: Path,
    run_pip_online: bool = False,
) -> dict[str, Any]:
    """Filter test files from `patch_path`, apply with official `tests.patch` in Docker, and run tests."""
    if not patch_path.exists():
        return {
            "passed": None,
            "tests_passed": 0,
            "tests_failed": 0,
            "status": "grader_error",
            "reason": "agent_patch_not_found",
        }
    raw_patch = patch_path.read_text(encoding="utf-8", errors="replace")
    if not raw_patch.strip():
        return {
            "passed": False,
            "tests_passed": 0,
            "tests_failed": 0,
            "status": "empty_patch",
        }

    filtered_patch = sanitize_and_filter_test_files(raw_patch)
    if not filtered_patch:
        return {
            "passed": False,
            "tests_passed": 0,
            "tests_failed": 0,
            "status": "empty_patch",
            "reason": "only_test_files_modified",
        }

    feat_dir = dataset_dir / repo / f"task{task_id}" / f"feature{fid}"
    tests_patch = feat_dir / "tests.patch"
    runner_sh = dataset_dir / repo / f"task{task_id}" / "runner.sh"
    if not tests_patch.exists() or not runner_sh.exists():
        return {
            "passed": None,
            "tests_passed": 0,
            "tests_failed": 0,
            "status": "grader_error",
            "reason": "dataset_tests_or_runner_not_found",
        }

    with tempfile.TemporaryDirectory(prefix="tanral_n3_solo_") as td:
        td_p = Path(td)
        (td_p / "agent.patch").write_text(filtered_patch, encoding="utf-8")
        (td_p / "tests.patch").write_bytes(tests_patch.read_bytes())
        runner_text = runner_sh.read_text(encoding="utf-8")
        if not run_pip_online:
            runner_text = strip_pip_commands(runner_text)
        runner_dst = td_p / "runner.sh"
        runner_dst.write_text(runner_text, encoding="utf-8")
        runner_dst.chmod(0o755)

        docker_cmd = ["docker", "run", "--rm"]
        if not run_pip_online:
            docker_cmd.extend(["--network", "none"])
        docker_cmd.extend([
            "--entrypoint", "bash",
            "-v", f"{td}:/patches",
            image,
            "/patches/runner.sh", "tests.patch", "agent.patch",
        ])

        try:
            proc = subprocess.run(
                docker_cmd,
                capture_output=True,
                text=True,
                timeout=300,
            )
        except subprocess.TimeoutExpired:
            return {
                "passed": None,
                "tests_passed": 0,
                "tests_failed": 0,
                "status": "grader_error",
                "reason": "docker_timeout_300s",
            }

        combined = (proc.stdout + "\n" + proc.stderr).strip()
        tp, tf, saw_pytest = parse_pytest_counts(combined)
        has_missing_resource = any(pat in combined for pat in MISSING_RESOURCE_PATTERNS)

        if proc.returncode == 0 and saw_pytest:
            return {
                "passed": True,
                "tests_passed": tp,
                "tests_failed": tf,
                "status": "passed",
                "returncode": 0,
            }
        if has_missing_resource:
            return {
                "passed": None,
                "tests_passed": tp,
                "tests_failed": tf,
                "status": "missing_resource",
                "returncode": proc.returncode,
                "tail": combined[-300:],
            }
        if saw_pytest:
            return {
                "passed": False,
                "tests_passed": tp,
                "tests_failed": tf,
                "status": "test_failed",
                "returncode": proc.returncode,
            }
        return {
            "passed": None,
            "tests_passed": 0,
            "tests_failed": 0,
            "status": "grader_error",
            "returncode": proc.returncode,
            "tail": combined[-300:],
        }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Offline solo-agent patch grader for Stage 4b N=3 pilot.")
    ap.add_argument(
        "--summary-only",
        action="store_true",
        help="Print archived individual_agent_feature_passed summaries without running Docker.",
    )
    ap.add_argument(
        "--dataset-dir",
        type=Path,
        default=Path(os.environ["COOPERBENCH_DATASET_DIR"]) if os.environ.get("COOPERBENCH_DATASET_DIR") else None,
        help="Path to frozen CooperBench dataset root (or set COOPERBENCH_DATASET_DIR).",
    )
    ap.add_argument("--arm", choices=("coop_n3", "tanral_n3"), default=None, help="Filter to one arm.")
    ap.add_argument("--task", default=None, help="Filter to one task as <repo>:<task_id> (e.g. pallets_jinja_task:1621).")
    ap.add_argument("--feature", type=int, default=None, help="Filter to one feature id (e.g. 3).")
    ap.add_argument(
        "--run-pip-online",
        action="store_true",
        help="Run unmodified runner.sh including pip install commands with container networking enabled (default is offline --network none using preinstalled image deps).",
    )
    ap.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Optional JSON file path to record replay verdicts, image digests, and timestamp without modifying eval.json.",
    )
    ap.add_argument(
        "--write",
        action="store_true",
        help="Write clean test verdicts back to eval.json (disabled by default; never overwrites on missing_resource/grader_error).",
    )
    args = ap.parse_args(argv)

    if not args.summary_only:
        if args.dataset_dir is None or not args.dataset_dir.is_dir():
            print(
                "Error: --dataset-dir (or COOPERBENCH_DATASET_DIR) must point to a valid CooperBench dataset directory "
                "(or pass --summary-only to inspect archived records without Docker).",
                file=sys.stderr,
            )
            return 2
        cached = local_images()
    else:
        cached = set()

    digest_cache: dict[str, str] = {}
    arms = (args.arm,) if args.arm else ("coop_n3", "tanral_n3")
    had_grader_error = False
    had_missing_resource = False
    replay_log: dict[str, Any] = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "network_mode": "online_pip" if args.run_pip_online else "none_preinstalled_deps",
        "test_file_filter": "cooperbench_sandbox_filter_test_files",
        "arms": {},
    }

    for arm in arms:
        arm_dir = N3_ROOT / arm / "seed1"
        if not arm_dir.exists():
            continue
        conf_pass = conf_decided = conf_missing = conf_err = 0
        arm_records: list[dict[str, Any]] = []
        for ev_path in sorted(arm_dir.glob("*/*/*/eval.json")):
            d = ev_path.parent
            repo = d.parts[-3]
            task_id = int(d.parts[-2])
            if args.task and args.task != f"{repo}:{task_id}":
                continue
            ev = json.loads(ev_path.read_text(encoding="utf-8"))
            if ev.get("merge_status") == "converged_identical_head":
                continue

            if args.summary_only:
                ind = ev.get("individual_agent_feature_passed") or {}
                if not ind:
                    print(f"[{arm}] {repo}:task{task_id} ({ev.get('merge_status')}): not graded individually")
                    continue
                if args.feature is not None:
                    ind = {k: v for k, v in ind.items() if int(k) == args.feature}
                passes = sum(1 for v in ind.values() if bool(v.get("passed")))
                if ev.get("merge_status") != "clean":
                    conf_pass += passes
                    conf_decided += len(ind)
                print(
                    f"[{arm}] {repo}:task{task_id} ({ev.get('merge_status')}) [archived]: "
                    f"solo {passes}/{len(ind)} -> "
                    f"{ {k: (bool(v.get('passed')), v.get('tests_passed'), v.get('tests_failed')) for k, v in ind.items()} }"
                )
                continue

            prefix = REPO_IMAGE_PREFIX.get(repo, "")
            img = f"{prefix}:task{task_id}"
            if img not in cached:
                print(f"[{arm}] {repo}:task{task_id} skipped (exact image {img} not cached locally)")
                arm_records.append({
                    "task": f"{repo}:task{task_id}",
                    "merge_status": ev.get("merge_status"),
                    "skipped": "exact_image_not_cached_locally",
                    "image": img,
                })
                continue

            if img not in digest_cache:
                digest_cache[img] = image_digest(img)

            res = json.loads((d / "result.json").read_text(encoding="utf-8"))
            fids = sorted(int(ag["feature_id"]) for ag in (res.get("agents") or {}).values())
            if args.feature is not None:
                fids = [f for f in fids if f == args.feature]
                if not fids:
                    continue

            ind_new: dict[str, Any] = {}
            all_clean_verdicts = True
            for fid in fids:
                pp = d / f"agent{fid}.patch"
                rec = grade_single_feature_in_docker(
                    args.dataset_dir,
                    img,
                    repo,
                    task_id,
                    fid,
                    pp,
                    run_pip_online=args.run_pip_online,
                )
                ind_new[str(fid)] = rec
                st_val = rec.get("status")
                if st_val not in ("passed", "test_failed", "empty_patch"):
                    all_clean_verdicts = False
                    if st_val == "missing_resource":
                        had_missing_resource = True
                    elif st_val == "grader_error":
                        had_grader_error = True

            if args.write and all_clean_verdicts and args.feature is None:
                ev["individual_agent_feature_passed"] = {
                    k: {
                        "passed": bool(v["passed"]),
                        "tests_passed": int(v["tests_passed"]),
                        "tests_failed": int(v["tests_failed"]),
                    }
                    for k, v in ind_new.items()
                }
                ev_path.write_text(json.dumps(ev, indent=2) + "\n", encoding="utf-8")

            passes = sum(1 for v in ind_new.values() if v.get("passed") is True)
            decided = sum(1 for v in ind_new.values() if v.get("status") in ("passed", "test_failed", "empty_patch"))
            missing = sum(1 for v in ind_new.values() if v.get("status") == "missing_resource")
            errs = sum(1 for v in ind_new.values() if v.get("status") == "grader_error")

            if ev.get("merge_status") != "clean":
                conf_pass += passes
                conf_decided += decided
                conf_missing += missing
                conf_err += errs

            summary_map = {
                k: {
                    "status": v.get("status"),
                    "passed": v.get("passed"),
                    "tests_passed": v.get("tests_passed"),
                    "tests_failed": v.get("tests_failed"),
                }
                for k, v in ind_new.items()
            }
            arm_records.append({
                "task": f"{repo}:task{task_id}",
                "merge_status": ev.get("merge_status"),
                "image": img,
                "image_digest": digest_cache[img],
                "passed": passes,
                "decided": decided,
                "missing_resource": missing,
                "grader_error": errs,
                "features": ind_new,
            })
            extra = []
            if missing:
                extra.append(f"{missing} missing_resource")
            if errs:
                extra.append(f"{errs} grader_error")
            extra_s = f" ({', '.join(extra)})" if extra else ""
            print(
                f"[{arm}] {repo}:task{task_id} ({ev.get('merge_status')}): "
                f"solo {passes}/{decided} decided{extra_s} -> {summary_map}"
            )

        if args.summary_only:
            if conf_decided:
                print(f"[{arm}] Conflicting graded tasks solo total [archived]: {conf_pass}/{conf_decided}")
        else:
            replay_log["arms"][arm] = {
                "tasks": arm_records,
                "conflicting_summary": {
                    "passed": conf_pass,
                    "decided": conf_decided,
                    "missing_resource": conf_missing,
                    "grader_error": conf_err,
                },
            }
            if conf_decided or conf_missing or conf_err:
                parts = []
                if conf_missing:
                    parts.append(f"{conf_missing} missing_resource")
                if conf_err:
                    parts.append(f"{conf_err} grader_error")
                suffix = f" ({', '.join(parts)})" if parts else ""
                print(
                    f"[{arm}] Conflicting graded tasks solo total: "
                    f"{conf_pass}/{conf_decided} decided{suffix}"
                )

    if args.out and not args.summary_only:
        args.out.write_text(json.dumps(replay_log, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote replay audit JSON -> {args.out}")

    if had_grader_error:
        return 1
    if had_missing_resource:
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
