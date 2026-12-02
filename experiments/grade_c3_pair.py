#!/root/tanral-lab/v25/cb/.venv/bin/python
"""Grade one ParallACT C3 pair with unmodified official cooperbench test_merged(..., backend="docker").

Handles both parallel scenarios (outputs/A.patch + outputs/B.patch) and sequential scenarios
(outputs/final.patch passed as both patch1 and patch2 to evaluate the single integrated serial HEAD).
"""
import argparse
import json
import time
from pathlib import Path

from cooperbench.eval.sandbox import test_merged

PA = Path("/home/scbench/bench/parallact")
CB = Path("/home/scbench/bench/cooperbench/dataset")
HM = "mixed-codexA-claudeB__deepseek-flash"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--scenario", required=True)
    ap.add_argument("--only", required=True, help="Exact or substring instance_id")
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    matches = sorted((PA / "dataset" / args.label).glob("*/*.json"))
    all_seeds = [json.loads(sf.read_text()) for sf in matches]
    target_seeds = [s for s in all_seeds if s["instance_id"] == args.only]
    if not target_seeds:
        target_seeds = [s for s in all_seeds if args.only in s["instance_id"]]
    if not target_seeds:
        raise SystemExit(f"No seed matching {args.only!r} under {PA / 'dataset' / args.label}")

    for seed in target_seeds:
        iid = seed["instance_id"]
        fam = seed["family"]
        c = seed["cb"]
        out = PA / "eval_outputs" / "cb" / args.label / iid / f"{args.scenario}.json"
        if out.exists() and not args.force:
            print(f"[SKIP GRADE] {iid} {args.scenario} already exists", flush=True)
            continue

        out_dir = PA / "run_outputs" / "custom" / HM / args.label / fam / iid / args.scenario / "outputs"
        if args.scenario.startswith("sequential_"):
            fp = out_dir / "final.patch"
            if not fp.exists():
                raise SystemExit(f"Missing sequential patch: {fp}")
            p1, p2 = fp, fp
        else:
            p1, p2 = out_dir / "A.patch", out_dir / "B.patch"
            if not p1.exists() or not p2.exists():
                raise SystemExit(f"Missing parallel patches in {out_dir}")

        t0 = time.time()
        eval_timeout = max(args.timeout, 1800) if "typst" in c["repo_name"].lower() else args.timeout
        try:
            res = test_merged(
                c["repo_name"],
                c["task_id"],
                c["feature_a"],
                c["feature_b"],
                patch1=p1,
                patch2=p2,
                timeout=eval_timeout,
                backend="docker",
                dataset_dir=CB,
            )
        except Exception as exc:
            res = {"error": repr(exc)[:500], "both_passed": False}
        res["seconds"] = round(time.time() - t0, 1)
        res["gold_conflict"] = c.get("gold_conflict")
        res["scenario"] = args.scenario
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(res, indent=1, default=str))

        f1 = (res.get("feature1") or {}).get("passed")
        f2 = (res.get("feature2") or {}).get("passed")
        m = (res.get("merge") or {}).get("status")
        print(
            f"[C3 GRADE] {args.scenario} {iid} merge={m} f1={f1} f2={f2} "
            f"pass={res.get('both_passed')} {res['seconds']}s",
            flush=True,
        )


if __name__ == "__main__":
    main()
