#!/usr/bin/env python3
"""Deterministically freeze an unbiased 30-pair (20 conflict + 10 non-conflict) CooperBench dataset
from official subsets/lite.json (seed=20261125) for Paper C1/C2/C3 confirmatory experiments.

Also writes:
  - manifest_c1_30.json   : 30 frozen pairs (20 conflict + 10 non-conflict, multi-repo stratified)
  - manifest_c3_20.json   : the 20 conflict pairs from C1 (for C3 cross-model/cross-harness & ablation)
  - manifest_smoke2.json  : 2 pairs (1 conflict + 1 non-conflict from C1 with cached local Docker images)
"""
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

CB_DATASET = Path("/home/scbench/bench/cooperbench/dataset")
LITE_FILE = CB_DATASET / "subsets" / "lite.json"
POOL_FILE = Path("/root/tanral-lab/v25/stage1/pool.json")
OUT_DIR = Path(__file__).resolve().parent / "manifests"
SEED = 20261125


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pool = json.loads(POOL_FILE.read_text())
    pmap = {(r["repo"], r["task_id"], min(r["fa"], r["fb"]), max(r["fa"], r["fb"])): r for r in pool}
    lite = json.loads(LITE_FILE.read_text())

    conflicts = []
    nonconflicts = []
    for t in lite["tasks"]:
        repo = t["repo"]
        task_id = t["task_id"]
        for pair in t["pairs"]:
            fa, fb = sorted(pair)
            # Verify feature.md exists locally
            f1 = CB_DATASET / repo / f"task{task_id}" / f"feature{fa}" / "feature.md"
            f2 = CB_DATASET / repo / f"task{task_id}" / f"feature{fb}" / "feature.md"
            if not (f1.exists() and f2.exists()):
                continue
            r = pmap.get((repo, task_id, fa, fb))
            if not r or r.get("conflict") is None:
                continue
            entry = {
                "id": f"{repo}:task{task_id}:f{fa}_f{fb}",
                "source": "official_lite",
                "repo": repo,
                "task_id": task_id,
                "features": [fa, fb],
                "conflict": bool(r["conflict"]),
                "gpt55_solo": r.get("solo"),
                "gpt55_coopgit": r.get("coopgit"),
            }
            if entry["conflict"]:
                conflicts.append(entry)
            else:
                nonconflicts.append(entry)

    # Sort deterministically before stratified sampling
    conflicts.sort(key=lambda x: (x["repo"], x["task_id"], x["features"]))
    nonconflicts.sort(key=lambda x: (x["repo"], x["task_id"], x["features"]))

    rng = random.Random(SEED)

    def stratified_sample(items: list[dict], k: int) -> list[dict]:
        by_repo: dict[str, list[dict]] = defaultdict(list)
        for it in items:
            by_repo[it["repo"]].append(it)
        repos = sorted(by_repo.keys())
        for r in repos:
            rng.shuffle(by_repo[r])
        picked: list[dict] = []
        # Round-robin across repos for broad repo/language diversity without cherry-picking
        idx = 0
        while len(picked) < k:
            progressed = False
            for r in repos:
                if idx < len(by_repo[r]) and len(picked) < k:
                    picked.append(by_repo[r][idx])
                    progressed = True
            if not progressed:
                break
            idx += 1
        picked.sort(key=lambda x: (x["repo"], x["task_id"], x["features"]))
        return picked

    picked_c = stratified_sample(conflicts, 20)
    picked_nc = stratified_sample(nonconflicts, 10)
    manifest_30 = picked_c + picked_nc
    # Stable index
    for i, item in enumerate(manifest_30, 1):
        item["pair_idx"] = i

    # Smoke2: pick 1 conflict + 1 non-conflict from manifest_30 whose images are already cached locally
    cached_tasks = {
        ("pallets_click_task", 2068),
        ("pallets_click_task", 2800),
        ("pallets_click_task", 2956),
        ("pallets_jinja_task", 1465),
        ("pallets_jinja_task", 1559),
        ("pallets_jinja_task", 1621),
        ("samuelcolvin_dirty_equals_task", 43),
        ("go_chi_task", 27),
        ("react_hook_form_task", 153),
    }
    smoke_c = [x for x in picked_c if (x["repo"], x["task_id"]) in cached_tasks][:1] or picked_c[:1]
    smoke_nc = [x for x in picked_nc if (x["repo"], x["task_id"]) in cached_tasks][:1] or picked_nc[:1]
    smoke2 = smoke_c + smoke_nc

    (OUT_DIR / "manifest_c1_30.json").write_text(json.dumps(manifest_30, indent=2) + "\n")
    (OUT_DIR / "manifest_c3_20.json").write_text(json.dumps(picked_c, indent=2) + "\n")
    (OUT_DIR / "manifest_smoke2.json").write_text(json.dumps(smoke2, indent=2) + "\n")

    meta = {
        "seed": SEED,
        "source": "cooperbench/dataset/subsets/lite.json",
        "total_pairs": len(manifest_30),
        "conflict_pairs": len(picked_c),
        "nonconflict_pairs": len(picked_nc),
        "unique_repos": len({x["repo"] for x in manifest_30}),
        "unique_tasks": len({(x["repo"], x["task_id"]) for x in manifest_30}),
        "repos_breakdown": dict(Counter(x["repo"] for x in manifest_30)),
        "conflict_repos_breakdown": dict(Counter(x["repo"] for x in picked_c)),
        "nonconflict_repos_breakdown": dict(Counter(x["repo"] for x in picked_nc)),
    }
    (OUT_DIR / "manifest_c1_30.meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))
    print("\nSmoke2:", [(x["id"], x["conflict"]) for x in smoke2])


if __name__ == "__main__":
    main()
