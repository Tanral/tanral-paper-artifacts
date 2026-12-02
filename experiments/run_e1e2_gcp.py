#!/usr/bin/env python3
"""Pipelined GCP Runner for E1 (CooperBench solo) & E2 (Prompt+Requirement-Matched Serial).

Runs `arm0_solo` and `arm2_serial_matched` across all 30 pairs in `manifest_c1_30.json`
(60 runs total; each run uses at most 1 active Vertex AI stream at a time), pipelining
completed runs into official CooperBench Docker grading (`--grade-only`).
"""
import argparse
import json
import os
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

EXP_DIR = Path(__file__).resolve().parent
CB_PYTHON = Path("/root/tanral-lab/v25/cb/.venv/bin/python")
TZ = timezone(timedelta(hours=8))


def ts() -> str:
    return datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S")


def _has_retriable_error(res_data: dict[str, Any]) -> bool:
    for a in (res_data.get("agents") or {}).values():
        if a.get("status") == "Error":
            err = str(a.get("error") or "").lower()
            if int(a.get("steps") or 0) == 0 or "timed out" not in err:
                return True
        elif (
            a.get("status") == "Submitted"
            and int(a.get("steps") or 0) <= 6
            and int(a.get("input_tokens") or 0) == 0
        ):
            return True
    return False


@dataclass
class Job:
    uid: str
    pair_id: str
    arm: str
    repo: str
    task_id: int
    is_typst: bool
    result_file: Path
    eval_file: Path
    run_proc: subprocess.Popen | None = None
    grade_proc: subprocess.Popen | None = None
    started_at: float = 0.0
    retries: int = 0


def build_jobs(manifest: Path, arms: list[str], run_prefix: str, seed: int) -> list[Job]:
    items = json.loads(manifest.read_text(encoding="utf-8"))
    # Put non-typst first so typst runs cleanly without blocking early pairs
    items.sort(key=lambda x: ("typst" in x["repo"].lower(), x["repo"], int(x["task_id"]), x["id"]))
    out_root = EXP_DIR / "runs"
    jobs: list[Job] = []
    # Run arm0_solo first (faster, 1 agent), then arm2_serial_matched (2 sequential agents)
    for arm in arms:
        for item in items:
            repo = item["repo"]
            tid = int(item["task_id"])
            feats = sorted(int(f) for f in item["features"])
            fstr = "_".join(f"f{f}" for f in feats)
            pid = item.get("id", f"{repo}:task{tid}:{fstr}")
            ldir = out_root / run_prefix / arm / f"seed{seed}" / repo / str(tid) / fstr
            uid = f"s{seed}__{arm}__{repo}_t{tid}_{fstr}"
            jobs.append(
                Job(
                    uid=uid,
                    pair_id=pid,
                    arm=arm,
                    repo=repo,
                    task_id=tid,
                    is_typst=("typst" in repo.lower()),
                    result_file=ldir / "result.json",
                    eval_file=ldir / "eval.json",
                )
            )
    return jobs


def worker_env() -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONUNBUFFERED"] = "1"
    return env


def spawn_run(job: Job, args: argparse.Namespace, log_dir: Path) -> None:
    cmd = [
        str(CB_PYTHON), "-u", str(EXP_DIR / "run_paper_c1.py"),
        "--manifest", str(args.manifest),
        "--only-pair", job.pair_id,
        "--arms", job.arm,
        "--seeds", str(args.seed),
        "--run-prefix", args.run_prefix,
        "--timeout", str(args.timeout),
        "--skip-grade",
    ]
    if args.force:
        cmd.append("--force")
    job.started_at = time.time()
    with open(log_dir / f"run-{job.uid}.log", "w", encoding="utf-8") as lf:
        job.run_proc = subprocess.Popen(cmd, cwd=str(EXP_DIR), env=worker_env(), stdout=lf, stderr=subprocess.STDOUT)


def spawn_grade(job: Job, args: argparse.Namespace, log_dir: Path) -> None:
    cmd = [
        str(CB_PYTHON), "-u", str(EXP_DIR / "run_paper_c1.py"),
        "--manifest", str(args.manifest),
        "--only-pair", job.pair_id,
        "--arms", job.arm,
        "--seeds", str(args.seed),
        "--run-prefix", args.run_prefix,
        "--grade-only",
    ]
    if args.force:
        cmd.append("--force")
    with open(log_dir / f"grade-{job.uid}.log", "w", encoding="utf-8") as lf:
        job.grade_proc = subprocess.Popen(cmd, cwd=str(EXP_DIR), env=worker_env(), stdout=lf, stderr=subprocess.STDOUT)


def mem_avail_mb() -> int:
    with open("/proc/meminfo", encoding="utf-8") as f:
        for line in f:
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) // 1024
    return 0


def disk_avail_gb() -> float:
    st = os.statvfs("/")
    return (st.f_bavail * st.f_frsize) / (1024 ** 3)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--arms", default="arm0_solo,arm2_serial_matched")
    ap.add_argument("--run-prefix", default="e1e2_solo_matched")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--timeout", type=int, default=1200)
    ap.add_argument("--max-run", type=int, default=4)
    ap.add_argument("--max-grade", type=int, default=3)
    ap.add_argument("--cooldown", type=float, default=3.0)
    ap.add_argument("--log-dir", required=True)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    log_dir = Path(args.log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    status_file = log_dir / "scheduler_status.json"

    jobs = build_jobs(Path(args.manifest), arms, args.run_prefix, args.seed)
    run_q: list[Job] = []
    grade_q: list[Job] = []
    active_r: list[Job] = []
    active_g: list[Job] = []
    done: list[Job] = []
    failed: list[Job] = []

    for j in jobs:
        if j.result_file.exists() and not args.force:
            prev = json.loads(j.result_file.read_text(encoding="utf-8"))
            if not _has_retriable_error(prev):
                if j.eval_file.exists():
                    done.append(j)
                else:
                    grade_q.append(j)
                continue
        run_q.append(j)

    t0 = time.time()
    last_launch = 0.0
    last_hb = 0.0
    print(
        f"[{ts()}] E1/E2 RUNNER START prefix={args.run_prefix} arms={arms} total={len(jobs)} "
        f"to_run={len(run_q)} to_grade={len(grade_q)} already_done={len(done)} "
        f"max_run={args.max_run} max_grade={args.max_grade}",
        flush=True,
    )

    while run_q or active_r or grade_q or active_g:
        still_r = []
        for j in active_r:
            rc = j.run_proc.poll() if j.run_proc else 0
            if rc is None:
                still_r.append(j)
            else:
                dt = time.time() - j.started_at
                ok = False
                if j.result_file.exists():
                    prev = json.loads(j.result_file.read_text(encoding="utf-8"))
                    if not _has_retriable_error(prev):
                        ok = True
                if ok:
                    print(f"[{ts()}] [RUN DONE] {j.uid} rc={rc} ({dt:.0f}s) -> grade_q", flush=True)
                    grade_q.append(j)
                elif j.retries < 1:
                    j.retries += 1
                    j.run_proc = None
                    print(f"[{ts()}] [RUN RETRY 1/1] {j.uid} rc={rc} ({dt:.0f}s)", flush=True)
                    run_q.append(j)
                else:
                    print(f"[{ts()}] [RUN FAIL] {j.uid} rc={rc} ({dt:.0f}s)", flush=True)
                    failed.append(j)
        active_r = still_r

        still_g = []
        for j in active_g:
            rc = j.grade_proc.poll() if j.grade_proc else 0
            if rc is None:
                still_g.append(j)
            elif rc == 0:
                print(f"[{ts()}] [GRADE DONE] {j.uid} rc={rc}", flush=True)
                done.append(j)
            else:
                print(f"[{ts()}] [GRADE FAIL] {j.uid} rc={rc}", flush=True)
                failed.append(j)
        active_g = still_g

        avail_mb = mem_avail_mb()
        avail_gb = disk_avail_gb()
        load1 = os.getloadavg()[0]
        typst_active = sum(1 for j in active_r + active_g if j.is_typst)

        # Admit grading
        while grade_q and len(active_g) < args.max_grade and avail_mb >= 4000:
            nxt = grade_q[0]
            if nxt.is_typst and typst_active >= 1:
                break
            grade_q.pop(0)
            spawn_grade(nxt, args, log_dir)
            active_g.append(nxt)
            if nxt.is_typst:
                typst_active += 1
            print(f"[{ts()}] [ADMIT GRADE] {nxt.uid} | load={load1:.1f} RAM={avail_mb}MiB Disk={avail_gb:.1f}GB", flush=True)

        # Admit runs
        if run_q and len(active_r) < args.max_run and avail_mb >= 4000 and avail_gb >= 15.0:
            if len(active_r) == 0 or (time.time() - last_launch >= args.cooldown):
                pick_idx = None
                for idx, cand in enumerate(run_q):
                    if cand.is_typst and typst_active >= 1:
                        continue
                    pick_idx = idx
                    break
                if pick_idx is not None:
                    nxt = run_q.pop(pick_idx)
                    spawn_run(nxt, args, log_dir)
                    active_r.append(nxt)
                    last_launch = time.time()
                    if nxt.is_typst:
                        typst_active += 1
                    print(
                        f"[{ts()}] [ADMIT RUN]   {nxt.uid} | run={len(active_r)}/{args.max_run} "
                        f"grade={len(active_g)}/{args.max_grade} load={load1:.1f} RAM={avail_mb}MiB Disk={avail_gb:.1f}GB",
                        flush=True,
                    )

        now = time.time()
        if now - last_hb >= 30.0:
            last_hb = now
            st_obj = {
                "ts": ts(),
                "elapsed_s": round(now - t0, 1),
                "total": len(jobs),
                "done": len(done),
                "failed": len(failed),
                "active_run": [j.uid for j in active_r],
                "active_grade": [j.uid for j in active_g],
                "run_q": len(run_q),
                "grade_q": len(grade_q),
                "load1": round(load1, 2),
                "avail_mb": avail_mb,
                "avail_gb": round(avail_gb, 1),
            }
            status_file.write_text(json.dumps(st_obj, indent=2) + "\n", encoding="utf-8")
            print(
                f"[{ts()}] [HB] done={len(done)}/{len(jobs)} fail={len(failed)} "
                f"active_r={len(active_r)} active_g={len(active_g)} rq={len(run_q)} gq={len(grade_q)} "
                f"load={load1:.1f} RAM={avail_mb}MiB Disk={avail_gb:.1f}GB",
                flush=True,
            )
        time.sleep(2.0)

    print(
        f"[{ts()}] E1/E2 ALL DONE: done={len(done)}/{len(jobs)} failed={len(failed)} "
        f"elapsed={(time.time() - t0)/60:.1f} min",
        flush=True,
    )
    if failed:
        print("FAILED:", [j.uid for j in failed], flush=True)


if __name__ == "__main__":
    main()
